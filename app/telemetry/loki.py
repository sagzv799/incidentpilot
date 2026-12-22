import re
import time
from string import Template
from typing import Any

from app.config import LokiSettings
from app.telemetry.http import JsonApi

MAX_LINE = 500

# Best effort. Organizations can add their own patterns.
SECRET_PATTERNS = [
    r"(?i)\b(?:bearer|basic)\s+[a-z0-9._~+/=-]{8,}",
    r"(?i)\b(?:password|passwd|pwd|secret|token|api[_-]?key)\b[\"']?\s*[=:]\s*[\"']?[^\s\"',;&]+",
    r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    r"\beyJ[\w-]+\.[\w-]+\.[\w-]+",
    r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)",
]


class LokiLogs:
    def __init__(self, settings: LokiSettings, lookback_minutes: int, api: JsonApi):
        self.settings = settings
        self.window = lookback_minutes * 60
        self.api = api
        self.secrets = [
            re.compile(p) for p in SECRET_PATTERNS + settings.redact_patterns
        ]

    def clean(self, line: str) -> str:
        for pattern in self.secrets:
            line = pattern.sub("[REDACTED]", line)
        return line[:MAX_LINE]

    async def logs(self, service: str) -> dict[str, Any]:
        end = time.time_ns()
        data = await self.api.get(
            "/loki/api/v1/query_range",
            {
                "query": Template(self.settings.query).safe_substitute(
                    service=service
                ),
                "start": end - self.window * 1_000_000_000,
                "end": end,
                "limit": self.settings.max_lines,
                "direction": "backward",
            },
        )
        entries = sorted(
            (int(timestamp), line)
            for stream in data["result"]
            for timestamp, line, *_ in stream["values"]
        )
        return {
            "window_minutes": self.window // 60,
            "logs": [
                f"{_iso(timestamp)} {self.clean(line)}"
                for timestamp, line in entries
            ],
            "note": (
                "Only the most recent matching lines are shown."
                if len(entries) >= self.settings.max_lines
                else "All matching lines are shown."
            ),
        }


def _iso(timestamp_ns: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(timestamp_ns // 10**9))

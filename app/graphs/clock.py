from datetime import UTC, datetime


def current_time() -> str:
    """For prompts. Models otherwise assume a date from their training data,
    and dismiss real alerts as being from the future."""
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    return f"Current time: {now}. Trust it over your own sense of the date."

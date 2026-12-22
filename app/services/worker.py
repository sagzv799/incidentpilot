"""Runs investigations from a queue kept in PostgreSQL.

Work survives restarts: a worker holds a short lease on each incident, and
another worker takes over when a lease runs out. LangGraph checkpoints let it
continue instead of starting again.
"""

import asyncio
import logging
import uuid

from app.config import WorkerSettings
from app.services.incidents import IncidentService

logger = logging.getLogger(__name__)


class Worker:
    def __init__(self, service: IncidentService, settings: WorkerSettings):
        self.service = service
        self.settings = settings
        self.id = str(uuid.uuid4())
        self.jobs: set[asyncio.Task] = set()

    async def run(self) -> None:
        try:
            while True:
                try:
                    await self.fill()
                except Exception:
                    # For example, the database is restarting.
                    logger.exception("Could not claim work; will try again")
                await asyncio.sleep(self.settings.poll_seconds)
        finally:
            for job in self.jobs:
                job.cancel()
            await asyncio.gather(*self.jobs, return_exceptions=True)

    async def fill(self) -> None:
        while len(self.jobs) < self.settings.concurrency:
            incident = await self.service.claim_next(
                self.id, self.settings.lease_seconds, self.settings.max_attempts
            )
            if incident is None:
                return
            job = asyncio.create_task(self.process(incident))
            self.jobs.add(job)
            job.add_done_callback(self.jobs.discard)

    async def process(self, incident) -> None:
        work = asyncio.create_task(self.service.advance(incident))
        heartbeat = asyncio.create_task(self.keep_lease(incident.id))
        try:
            done, _ = await asyncio.wait(
                {work, heartbeat}, return_when=asyncio.FIRST_COMPLETED
            )
            if work not in done:
                logger.warning("Lost the lease on incident %s", incident.id)
                return
            await self.service.finish(incident.id, self.id, work.result())
        except asyncio.CancelledError:
            # Shutting down: let another worker continue right away.
            await self.service.release(incident.id, self.id)
            raise
        except Exception as exc:
            logger.exception("Investigation failed: %s", incident.id)
            await self.service.record_failure(
                incident.id, self.id, exc,
                self.settings.max_attempts, self.settings.retry_seconds,
            )
        finally:
            for task in (work, heartbeat):
                task.cancel()
            await asyncio.gather(work, heartbeat, return_exceptions=True)

    async def keep_lease(self, incident_id: str) -> None:
        """Return when the lease is lost."""
        renewed = asyncio.get_running_loop().time()
        while True:
            await asyncio.sleep(self.settings.lease_seconds / 3)
            try:
                if not await self.service.renew(
                    incident_id, self.id, self.settings.lease_seconds
                ):
                    return
                renewed = asyncio.get_running_loop().time()
            except Exception:
                logger.exception("Could not renew the lease on %s", incident_id)
                elapsed = asyncio.get_running_loop().time() - renewed
                if elapsed >= self.settings.lease_seconds:
                    return

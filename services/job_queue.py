"""Async job queue for background generation."""
import asyncio
from models.job import GenerationJob


class JobQueue:
    def __init__(self):
        self.queue = asyncio.Queue()
        self.jobs: dict[str, GenerationJob] = {}
        self._worker_task = None

    async def start_worker(self, generate_fn):
        """Start the background worker. generate_fn is an async callable."""
        self._generate_fn = generate_fn
        self._worker_task = asyncio.create_task(self._worker())

    async def _worker(self):
        while True:
            job = await self.queue.get()
            job.status = "running"
            try:
                await self._generate_fn(job)
                job.status = "done"
            except Exception as e:
                job.status = "failed"
                job.error = str(e)
                import traceback
                traceback.print_exc()
            finally:
                self.queue.task_done()

    async def submit(self, job: GenerationJob) -> str:
        self.jobs[job.id] = job
        await self.queue.put(job)
        return job.id

    def get(self, job_id: str) -> GenerationJob:
        return self.jobs.get(job_id)

    def list_active(self) -> list[dict]:
        return [j.to_dict() for j in self.jobs.values()
                if j.status in ("queued", "running")]

    def list_recent(self, limit=20) -> list[dict]:
        all_jobs = sorted(self.jobs.values(), key=lambda j: j.created, reverse=True)
        return [j.to_dict() for j in all_jobs[:limit]]

    async def shutdown(self):
        if self._worker_task:
            self._worker_task.cancel()

"""Job queue status API routes."""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api", tags=["Jobs"])


@router.get("/jobs")
async def list_jobs(request: Request):
    queue = request.app.state.job_queue
    return {"active": queue.list_active(), "recent": queue.list_recent()}


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, request: Request):
    queue = request.app.state.job_queue
    job = queue.get(job_id)
    if not job:
        return JSONResponse(status_code=404, content={"error": "Job not found"})
    return job.to_dict()

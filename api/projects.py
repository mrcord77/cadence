"""Project and character pack API routes."""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api", tags=["Projects"])


# ── Projects ──
@router.get("/projects")
async def list_projects(request: Request):
    svc = request.app.state.project_service
    return {"projects": svc.list_all()}

@router.post("/projects")
async def save_project(request: Request):
    svc = request.app.state.project_service
    body = await request.json()
    pid = svc.save(body)
    return {"saved": True, "id": pid}

@router.get("/projects/{project_id}")
async def load_project(project_id: str, request: Request):
    svc = request.app.state.project_service
    data = svc.load(project_id)
    if not data:
        return JSONResponse(status_code=404, content={"error": "Not found"})
    return data

@router.delete("/projects/{project_id}")
async def delete_project(project_id: str, request: Request):
    svc = request.app.state.project_service
    ok = svc.delete(project_id)
    if not ok:
        return JSONResponse(status_code=404, content={"error": "Not found"})
    return {"deleted": True}


# ── Character Packs ──
@router.get("/packs")
async def list_packs(request: Request):
    svc = request.app.state.pack_service
    return {"packs": svc.list_all()}

@router.post("/packs")
async def save_pack(request: Request):
    body = await request.json()
    svc = request.app.state.pack_service
    pid = svc.save(body["name"], body["characters"])
    return {"saved": True, "id": pid}

@router.get("/packs/{pack_id}")
async def load_pack(pack_id: str, request: Request):
    svc = request.app.state.pack_service
    data = svc.load(pack_id)
    if not data:
        return JSONResponse(status_code=404, content={"error": "Not found"})
    return data

@router.delete("/packs/{pack_id}")
async def delete_pack(pack_id: str, request: Request):
    svc = request.app.state.pack_service
    ok = svc.delete(pack_id)
    if not ok:
        return JSONResponse(status_code=404, content={"error": "Not found"})
    return {"deleted": True}

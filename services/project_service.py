"""Project management — save, load, list, delete."""
import os, json, re
from config import PROJECTS_DIR


class ProjectService:
    def __init__(self):
        os.makedirs(PROJECTS_DIR, exist_ok=True)

    def list_all(self) -> list[dict]:
        projects = []
        for f in sorted(os.listdir(PROJECTS_DIR)):
            if f.endswith(".json"):
                try:
                    with open(os.path.join(PROJECTS_DIR, f)) as fh:
                        data = json.load(fh)
                    data["id"] = f[:-5]
                    projects.append(data)
                except:
                    pass
        return projects

    def save(self, data: dict) -> str:
        name = data.get("name", "untitled")
        safe = re.sub(r'[^\w\-]', '-', name.lower()).strip('-')
        path = os.path.join(PROJECTS_DIR, f"{safe}.json")
        with open(path, "w") as f:
            json.dump(data, f, indent=2)
        return safe

    def load(self, project_id: str) -> dict:
        path = os.path.join(PROJECTS_DIR, f"{project_id}.json")
        if not os.path.isfile(path):
            return None
        with open(path) as f:
            return json.load(f)

    def delete(self, project_id: str) -> bool:
        path = os.path.join(PROJECTS_DIR, f"{project_id}.json")
        if os.path.isfile(path):
            os.remove(path)
            return True
        return False

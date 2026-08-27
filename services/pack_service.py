"""Character pack management — save, load, list, delete voice groups."""
import os, json
from config import PROJECTS_DIR

PACKS_DIR = os.path.join(PROJECTS_DIR, "packs")
os.makedirs(PACKS_DIR, exist_ok=True)


class PackService:
    def list_all(self):
        packs = []
        for f in sorted(os.listdir(PACKS_DIR)):
            if f.endswith(".json"):
                try:
                    with open(os.path.join(PACKS_DIR, f)) as fh:
                        data = json.load(fh)
                    data["id"] = f[:-5]
                    packs.append(data)
                except:
                    pass
        return packs

    def save(self, name, characters):
        safe = name.lower().replace(" ", "-")
        path = os.path.join(PACKS_DIR, f"{safe}.json")
        pack = {"name": name, "characters": characters}
        with open(path, "w") as f:
            json.dump(pack, f, indent=2)
        return safe

    def load(self, pack_id):
        path = os.path.join(PACKS_DIR, f"{pack_id}.json")
        if not os.path.isfile(path):
            return None
        with open(path) as f:
            return json.load(f)

    def delete(self, pack_id):
        path = os.path.join(PACKS_DIR, f"{pack_id}.json")
        if os.path.isfile(path):
            os.remove(path)
            return True
        return False

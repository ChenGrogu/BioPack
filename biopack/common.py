from pathlib import Path
import hashlib
import importlib
import json
import os

_checkout=Path(__file__).resolve().parents[1]
_default_root=_checkout if (_checkout/'task_specs').is_dir() else Path(__file__).resolve().parent/'_resources'
ROOT = Path(os.environ.get("BIOPACK_ROOT", _default_root)).resolve()

class BioPackError(Exception):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)

def require(condition, code, message):
    if not condition:
        raise BioPackError(code, message)

def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")

def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def resolve(base, value):
    path = Path(value)
    return path.resolve() if path.is_absolute() else (Path(base) / path).resolve()

def plugin(name):
    module, function = name.split(":")
    return getattr(importlib.import_module(module), function)

def catalog():
    specs=[read_json(p) for p in sorted((ROOT / "task_specs").glob("*/*/spec.json"))]
    registry=ROOT/'taxonomy/extensions.json'
    for entry in read_json(registry).get('specs',[]) if registry.exists() else []:
        path=resolve(ROOT,entry); require(path.is_relative_to(ROOT),'E_CATALOG','Extension outside installation')
        spec=read_json(path); require(spec['contract_id'] not in {s['contract_id'] for s in specs},'E_CATALOG','Extension cannot overwrite a frozen contract')
        specs.append(spec)
    from biopack.interfaces.registry import extra_specs
    for spec in extra_specs():
        require(spec['contract_id'] not in {s['contract_id'] for s in specs},'E_CATALOG','Interface cannot overwrite an existing contract')
        specs.append(spec)
    return specs

def contract(cid):
    found = [s for s in catalog() if s["contract_id"] == cid]
    require(len(found) == 1, "E_CONTRACT", f"Unknown contract: {cid}")
    return found[0]

def tools_registry():
    records=read_json(ROOT / "tools/registry.json")["tools"]
    sidecar=Path(os.environ.get('BIOPACK_BUNDLE_REGISTRY',Path.home()/'.biopack/bundles.json'))
    if sidecar.exists():
        extra=read_json(sidecar)['tools']; known={r['tool_id'] for r in records}
        require(not known.intersection(t['tool_id'] for t in extra),'E_TOOL','Bundle registration conflicts with a built-in tool')
        records+=extra
    return records

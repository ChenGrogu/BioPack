from biopack.common import sha256, write_json
from biopack.web.workflows import bundle_sif_issue


def test_sif_preflight_rejects_missing_truncated_or_changed_file(tmp_path):
    manifest = tmp_path / "workflow.json"
    write_json(manifest, {"nodes": [{"id": "first", "bundle": "bundle.json"}]})
    image = tmp_path / "image.sif"
    image.write_bytes(b"test-image")
    spec = {"path": "image.sif", "sha256": sha256(image), "status": "passed", "size_bytes": 10}
    write_json(tmp_path / "bundle.json", {"artifacts": {"sif": spec}})
    item = {"manifest": str(manifest)}
    assert bundle_sif_issue(item, verify=True) is None
    image.write_bytes(b"short")
    assert bundle_sif_issue(item) == {"node": "first", "code": "E_CHECKSUM"}
    image.write_bytes(b"fake-image")
    assert bundle_sif_issue(item, verify=True) == {"node": "first", "code": "E_CHECKSUM"}
    image.unlink()
    assert bundle_sif_issue(item) == {"node": "first", "code": "E_ASSET"}


def test_workflow_checks_every_binding_of_shared_image(tmp_path, monkeypatch):
    manifest = tmp_path / "workflow.json"
    write_json(manifest, {"nodes": [{"id": n, "bundle": n + ".json"} for n in ("a", "b")]})
    image = tmp_path / "image.sif"
    image.write_bytes(b"test-image")
    for node, expected in [("a", sha256(image)), ("b", "0"*64)]:
        write_json(tmp_path / (node + ".json"), {"artifacts": {"sif": {
            "path": image.name, "sha256": expected, "status": "passed"}}})
    seen = []
    monkeypatch.setattr("biopack.web.workflows.sha256", lambda path: seen.append(path) or sha256(path))
    assert bundle_sif_issue({"manifest": manifest}, verify=True) == {"node": "b", "code": "E_CHECKSUM"}
    assert seen == [image.resolve()]


def test_workflow_missing_sif_leaves_docker_available(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from biopack.web.app import create_app
    manifest = tmp_path / "workflow.json"
    write_json(manifest, {"nodes": [{"id":"one", "bundle":"bundle.json"}]})
    write_json(tmp_path / "bundle.json", {"artifacts": {"sif": {"path":"missing.sif","sha256":"0"*64,"status":"passed"}}})
    registry = tmp_path / "registry.json"
    write_json(registry, {"workflows":[{"name":"Test", "id":"one","nodes":["one"],"scope":"test",
        "validation":{"singularity":"passed"},"manifest":str(manifest),"manifest_sha256":sha256(manifest)}]})
    monkeypatch.setenv("BIOPACK_WORKFLOW_REGISTRY", str(registry))
    token = "local-qa-test-only-no-live-service"
    app = create_app(tmp_path / "state",token=token,start_worker=False)
    with TestClient(app,headers={"Authorization":"Bearer "+token}) as client:
        row = client.get("/api/workflows").json()[0]
        assert row["validation"]["singularity"] == "passed"
        assert row["sif_issue"] == {"node":"one","code":"E_ASSET"}
        body = {"mode":"workflow", "workflow_id":"one"}
        for runtime in ("apptainer", "singularity"):
            response = client.post("/api/jobs", json={**body,"runtime":runtime})
            assert response.status_code == 422
            assert "E_ASSET" in response.text and str(tmp_path) not in response.text
        assert client.post("/api/jobs", json={**body,"runtime":"docker"}).status_code == 201

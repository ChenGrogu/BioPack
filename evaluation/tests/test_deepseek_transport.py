import io
import json
from unittest.mock import patch

import pytest

from biopack.common import BioPackError
from biopack.packaging.http_model import completion


@pytest.mark.parametrize("endpoint,model,flash", [
    ("https://api.deepseek.com", "deepseek-flash", True),
    ("https://api.deepseek.com/v1/", "deepseek-v4-flash", True),
    ("https://api.deepseek.com.example.org", "deepseek-flash", False),
    ("https://api.deepseek.com", "deepseek-v4-pro", False),
])
def test_flash_json_budget(endpoint, model, flash):
    config = dict(base_url=endpoint, model=model, response_mode="json_object", max_output_tokens=8192)
    response = {"choices": [{"finish_reason": "length", "message": {"content": "{}"}}]}
    with patch("biopack.packaging.http_model.urllib.request.build_opener") as opener:
        opener.return_value.open.return_value = io.BytesIO(json.dumps(response).encode())
        with pytest.raises(BioPackError) as error:
            completion(config, "dummy", "test", {}, {"type": "object"})
        assert error.value.code == "E_MODEL_INCOMPLETE"
        body = json.loads(opener.return_value.open.call_args.args[0].data)
        assert body.get("thinking") == ({"type": "disabled"} if flash else None)
        assert body["max_tokens"] == 8192
        assert body["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize("content,code", [("{}", "E_MODEL_SCHEMA"), ("{", "E_MODEL_RESPONSE")])
def test_invalid_flash_response_retried_once_and_logged(tmp_path, content, code):
    from biopack.packaging.model import Model
    cfg = dict(provider="openai_compatible", base_url="https://api.deepseek.com",
               model="deepseek-flash", response_mode="json_object", max_calls=2)
    schema = {"type":"object", "properties":{"files":{"type":"array"}}, "required":["files"]}
    model = Model(cfg, tmp_path, api_key="dummy")
    def reply(value):
        return io.BytesIO(json.dumps({"choices":[{"message":{"content":value}}]}).encode())
    with patch("biopack.packaging.http_model.urllib.request.build_opener") as opener:
        opener.return_value.open.side_effect = [reply(content), reply('{"files":[]}')]
        assert model.ask("select_files", {}, schema) == {"files":[]}
        calls = model.usage["calls"]
        assert [row["status"] for row in calls] == ["failed", "passed"]
        assert calls[0]["error"]["code"] == code
        assert "format_feedback" in (tmp_path/"001-select_files_format_retry"/"prompt.txt").read_text(encoding="utf-8")
        with pytest.raises(BioPackError) as exc:
            model.ask("discovery", {}, schema)
        assert exc.value.code == "E_MODEL_BUDGET"
        assert opener.return_value.open.call_count == 2


def test_numbered_evidence_preserves_exact_text_and_rejects_foreign_lines():
    from biopack.packaging.planner import SourceLines, validate_evidence
    from biopack.packaging.schemas import EVIDENCE
    from jsonschema import validate
    sources = [{"source_id":"repo", "evidence":[
        {"file":"a.py","text":"\n    x = 2  \r\nreturn x"},
        {"file":"b.py","text":"return y"}]}]
    index = SourceLines(sources)
    item = {"file":"a.py", "source_id":"repo", "ref":"L1", "supports":"definition"}
    validate(item, index.schema(EVIDENCE))
    resolved = index.expand(item)
    validate(resolved, EVIDENCE)
    assert resolved["quote"] == "    x = 2  "
    validate_evidence([resolved], sources)
    for override in ({"ref":"L3"}, {"source_id":"other"}, {"ref":"L9999"}):
        with pytest.raises(BioPackError) as error:
            index.expand({**item, **override})
        assert error.value.code == "E_EVIDENCE"

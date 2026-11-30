import tomllib
from pathlib import Path
import pytest
import biopack


def test_source_distribution_and_module_versions_agree():
    root=Path(__file__).resolve().parents[2]
    metadata=tomllib.loads((root/'pyproject.toml').read_text(encoding='utf8'))
    assert biopack.__version__==metadata['project']['version']


def test_generation_gets_dimension_and_mapped_filesystem_constraints():
    from biopack.packaging.generator import generate
    from evaluation.tests.test_contract_planning import capability,source_report,plan
    cap=capability();cap.update(environment={'pip':[]},execution_plan=plan())
    class Captured(Exception):pass
    class Model:
        def ask(self,purpose,payload,schema):
            self.payload=payload;raise Captured()
    model=Model()
    with pytest.raises(Captured):generate(model,cap,source_report())
    assert 'Do not hard-code example row/feature counts' in model.payload['instruction']
    assert 'does not permit POSIX mode changes' in model.payload['instruction']

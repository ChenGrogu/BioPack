"""Public ABI information and its version must be equal across study arms."""
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import experiment_freeze as freezer
import experiment_onboarding as harness
from biopack.common import BioPackError, ROOT, read_json, write_json
from biopack.study import verify_files


def test_generic_receives_same_public_output_rules_as_production_generator(monkeypatch):
    from biopack.packaging import generator, contracts, evidence
    monkeypatch.setattr(contracts, 'verify_plan', lambda *a: None)
    monkeypatch.setattr(evidence, 'source_context', lambda *a, **kw: [])
    monkeypatch.setattr(generator, 'verify_generation', lambda *a: None)
    class Capture:
        def ask(self, stage, payload, schema):
            self.payload = payload
            return {}
    model = Capture()
    cid = 'differential_expression/bulk_design_counts@1.0.0'
    generator.generate(model, dict(contract_id=cid, execution_plan={'unit_test': True}, entrypoint='native', name='test', source_ids=[]), {'sources': []})
    generic = harness.public_interface(cid)
    assert generic['output_semantics'] == model.payload['output_semantics']
    assert '`tested` or `filtered_or_unestimable`' in generic['output_semantics']
    assert 'relative' in harness.API and 'core_descriptor' in harness.API


def test_public_document_change_invalidates_a_frozen_experiment(tmp_path, monkeypatch):
    monkeypatch.setattr(freezer, 'ROOT', tmp_path)
    (tmp_path/'evaluation').mkdir(); (tmp_path/'docs').mkdir()
    for name in ('budget_model.py', 'experiment_reader.py', 'experiment_onboarding.py',
                 'experiment_supervisor.py', 'experiment_judge.py', 'experiment_freeze.py', 'experiment_storage.py'):
        (tmp_path/'evaluation'/name).write_text('# unit-test fixture only\n')
    doc = tmp_path/'docs/output-semantics.md'; doc.write_text('immutable public field rules')
    manifest = tmp_path/'manifest.json'; write_json(manifest, {'cases': []})
    lock = tmp_path/'lock.json'; freezer.freeze(manifest, lock)
    files = read_json(lock)['files']
    assert str(doc) in files
    verify_files(files)
    doc.write_text('changed field rules')
    with pytest.raises(BioPackError, match='Changed or missing'):
        verify_files(files)

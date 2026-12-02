"""Delivery repair must not erase failed stages or change the accepted analysis."""
import importlib.util
import json
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location('bridge_qualification',
    Path(__file__).parents[2] / 'evaluation/gpb_workbench_qualification.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def setup_runner(tmp_path):
    runner = module.Followup.__new__(module.Followup)
    runner.folder = tmp_path
    runner.job_root = tmp_path / 'state/jobs/test'
    runner.endpoint = '/project'
    runner.ui = {'call_id':'call'}
    runner.api = lambda *a, **kw: {'job':{'status':'partial'}}
    bundle = dict(image_id='sha256:fixed', generation={'adapter_sha256':'unchanged'},
                  interface_configuration={'contract_id':'frozen@1.0.0'},
                  validation={'interface_and_execution':'passed'})
    path = runner.job_root / 'output/methods/selected/bundle.json'
    module.write(path, bundle)
    module.write(runner.job_root / 'output/state.json', {'capabilities':{
        'selected':{'status':'passed','bundle':'methods/selected/bundle.json'},
        'unselected':{'status':'blocked','reason':'outside selected workflow'}}})
    return runner, path, bundle


def test_partial_job_requires_selected_execution_pass(tmp_path):
    runner, path, _ = setup_runner(tmp_path)
    assert runner.bundle()[0] == path
    state = module.read(runner.job_root / 'output/state.json')
    state['capabilities']['selected']['status'] = 'failed'
    module.write(runner.job_root / 'output/state.json', state)
    with pytest.raises(AssertionError):
        runner.bundle()


@pytest.mark.parametrize('field,value', [('image_id','sha256:replacement'),
    ('generation',{'adapter_sha256':'changed'}), ('interface_configuration',{'contract_id':'different'})])
def test_recovery_cannot_replace_science(tmp_path, field, value):
    runner, original, bundle = setup_runner(tmp_path)
    repaired = tmp_path / 'new-delivery/bundle.json'
    bundle[field] = value
    module.write(repaired, bundle)
    receipt = tmp_path / 'recovery.json'
    module.write(receipt, dict(status='passed', original_bundle_sha256=module.sha(original),
        bundle=str(repaired), bundle_sha256=module.sha(repaired)))
    module.write(tmp_path / 'delivery-selection.json',
                 {'recovery_receipt':str(receipt),'sha256':module.sha(receipt)})
    with pytest.raises(AssertionError):
        runner.bundle()

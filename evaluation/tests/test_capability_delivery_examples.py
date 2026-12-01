import json
from pathlib import Path
import pytest
from evaluation.capability_delivery_examples import compatible_examples,interface_definition

def write(path,document):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(document))

def test_shared_environment_does_not_select_another_tasks_request(tmp_path):
    bundle=tmp_path/'count.bundle.json';write(bundle,{'contract_id':'region_quantification/counts@1.0.0'})
    wrong=tmp_path/'validation-inputs/request.json';write(wrong,{'contract_id':'differential_accessibility/counts@1.0.0'})
    right=tmp_path/'examples/counts/request.json';write(right,{'contract_id':'region_quantification/counts@1.0.0'})
    accepted,rejected=compatible_examples(bundle)
    assert accepted==[right] and rejected[0]['path']==str(wrong)
    assert rejected[0]['reason']=='different_interface'

def test_same_task_different_version_is_not_a_drop_in_example(tmp_path):
    bundle=tmp_path/'bundle.json';write(bundle,{'contract_id':'cell_annotation/reference_transfer@2.0.0'})
    write(tmp_path/'examples/0/request.json',{'contract_id':'cell_annotation/reference_transfer@1.0.0'})
    accepted,rejected=compatible_examples(bundle)
    assert accepted==[] and len(rejected)==1

def test_named_definition_selected_by_identity_not_first_filename(tmp_path):
    bundle=tmp_path/'counts.bundle.json';write(bundle,{'contract_id':'counts/v1@1.0.0'})
    write(tmp_path/'interface.json',{'contract_id':'differential/v1@1.0.0'})
    target=tmp_path/'counts.interface.json';write(target,{'contract_id':'counts/v1@1.0.0'})
    assert interface_definition(bundle)==target
    write(tmp_path/'duplicate.interface.json',{'contract_id':'counts/v1@1.0.0'})
    with pytest.raises(ValueError,match='exactly one'):interface_definition(bundle)

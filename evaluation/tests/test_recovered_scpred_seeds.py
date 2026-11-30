"""Selection guards only; no synthetic data are used for scientific claims."""
import copy
import pytest
from biopack.common import write_json, read_json, sha256
from evaluation.recovered_scpred_seed_study import selected_requests


def selection(root):
    rows=[]
    for dataset in ('muraro_all_donors','segerstolpe_all_donors','baron_added_donor_4'):
        source=root/(dataset+'.json')
        original=dict(inputs={'query':dict(path='original.h5ad',sha256='fixture')},parameters={'mode':'fixed'},execution={'seed':17,'timeout_seconds':7200})
        write_json(source,original)
        for seed in (29,43):
            request=copy.deepcopy(original);request['execution']['seed']=seed
            request['inputs']['query']['path']='transport.h5ad'
            path=root/(dataset+str(seed)+'.json');write_json(path,request)
            rows.append(dict(dataset=dataset,seed=seed,request=str(path),request_sha256=sha256(path),source_request=str(source),source_request_sha256=sha256(source)))
    return dict(formal_generation_attempts_at_selection=0,requests=rows)


def test_original_seed_only_change_accepts_transport_path_difference(tmp_path):
    assert len(selected_requests(selection(tmp_path)))==6


def test_same_number_of_rows_cannot_hide_missing_dataset_seed(tmp_path):
    protocol=selection(tmp_path);protocol['requests'][-1]=dict(protocol['requests'][0])
    with pytest.raises(Exception,match='six seed/input combinations'):
        selected_requests(protocol)


def test_changed_resource_budget_cannot_be_called_same_seed_experiment(tmp_path):
    protocol=selection(tmp_path);row=protocol['requests'][0];request=read_json(row['request'])
    request['execution']['timeout_seconds']=9999;write_json(row['request'],request);row['request_sha256']=sha256(row['request'])
    with pytest.raises(Exception,match='may not change other'):
        selected_requests(protocol)

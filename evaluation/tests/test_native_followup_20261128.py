from pathlib import Path
import pytest
from evaluation.native_followup_20261128 import redirect_multivi_command, native_pair, MULTIVI


def command():
    c=['docker','run','--rm','--name','old','--label','biopack.reference.owner=old','-e','PYTHONHASHSEED=17','--network','none']
    for target in ('outputs','work','cache','reference','inputs'):
        c+=['--mount',f'type=bind,source=/historical/{target},target=/{target}'+(',readonly' if target in ('reference','inputs') else '')]
    return c+['--entrypoint','python',MULTIVI,'/reference/multivi_original_full.py','/request.json','/outputs']


def test_replay_keeps_direct_original_entrypoint_and_inputs(tmp_path):
    c=redirect_multivi_command(command(),tmp_path)
    assert '--rm' not in c and '--name' not in c and '--label' not in c
    assert 'PYTHONHASHSEED=17' in c
    assert 'type=bind,source=/historical/inputs,target=/inputs,readonly' in c
    assert '/reference/multivi_original_full.py' in c


def test_observer_entrypoint_is_rejected(tmp_path):
    c=command();c[-3]='/reference/observer.py'
    with pytest.raises(Exception,match='no observer'):redirect_multivi_command(c,tmp_path)


def test_duplicate_native_mount_is_rejected(tmp_path):
    c=command();c[2:2]=['--mount','type=bind,source=/wrong,target=/outputs']
    with pytest.raises(Exception,match='Duplicate'):redirect_multivi_command(c,tmp_path)


def native_fixture(folder,values='cell1\t0.1\t0.2\ncell2\t0.3\t0.4\n'):
    folder.mkdir();(folder/'reference.tsv').write_text('object_id\t0\t1\n'+values)
    for role in ('rna','atac'):(folder/(role+'_features.txt')).write_text('feature1\nfeature2\n')


def test_native_difference_retains_frozen_tolerance(tmp_path):
    a,b=tmp_path/'a',tmp_path/'b';native_fixture(a);native_fixture(b,'cell1\t0.1\t0.2\ncell2\t0.3\t0.41\n')
    result=native_pair(a,b);assert result['status']=='failed' and result['mismatched_coordinates']==1
    assert result['rtol']==1e-4 and result['atol']==1e-5


def test_native_identity_order_is_mandatory(tmp_path):
    a,b=tmp_path/'a',tmp_path/'b';native_fixture(a);native_fixture(b,'cell2\t0.3\t0.4\ncell1\t0.1\t0.2\n')
    with pytest.raises(Exception,match='identity/order'):native_pair(a,b)


def test_native_feature_identity_is_mandatory(tmp_path):
    a,b=tmp_path/'a',tmp_path/'b';native_fixture(a);native_fixture(b)
    (b/'rna_features.txt').write_text('different\n')
    with pytest.raises(Exception,match='selected features'):native_pair(a,b)

import copy
import anndata as ad
import pytest
from biopack.common import ROOT, BioPackError, read_json, sha256
from biopack.validation import validate_inputs
from biopack.execution import auxiliary_checksums
from evaluation.arena_reference_runs import reference_scripts


def test_paired_example_is_available_to_default_packaging():
    from biopack.common import contract
    from biopack.packaging.controller import test_requests as select_requests
    spec=contract('differential_expression/bulk_paired_counts@1.0.0')
    selected=select_requests(spec,{},ROOT/'examples/sources.yaml')
    assert selected==[ROOT/'examples/fixtures/paired-bulk/request.json']
    validate_inputs(read_json(selected[0]),selected[0].parent)


@pytest.fixture
def paired(tmp_path):
    folder=ROOT/'examples/fixtures/paired-bulk'
    return read_json(folder/'request.json'),ad.read_h5ad(folder/'counts.h5ad'),tmp_path


@pytest.mark.parametrize('case,code',[
    ('legal',None),('missing_pair','E_PAIRING'),('duplicate_condition','E_PAIRING'),
    ('source_conflict','E_PAIRING'),('unpaired_contract','E_ID'),('sample_order','E_ID'),
    ('fractional','E_SCALE'),('batch','E_DESIGN'),('two_pairs','E_REPLICATES'),
    ('zero_library','E_ZERO_LIBRARY'),('wrong_unit','E_SCHEMA'),('absent_contrast','E_CONTRAST')])
def test_pairing_and_scientific_units(paired,case,code):
    request,a,folder=paired
    if case=='missing_pair':a=a[1:].copy()
    elif case=='duplicate_condition':a.obs.loc[a.obs.index[1],'condition']='untrt'
    elif case=='source_conflict':a.obs['source_subject_id']=a.obs.source_subject_id.astype(str);a.obs.loc[a.obs.index[1],'source_subject_id']='wrong_source'
    elif case=='unpaired_contract':request['contract_id']='differential_expression/bulk_counts@1.0.0'
    elif case=='sample_order':a.obs['sample_id']=list(reversed(a.obs.sample_id))
    elif case=='fractional':a.layers['counts']=a.layers['counts'].astype(float);a.layers['counts'].data[0]+=0.5
    elif case=='batch':a.obs['batch']=['a','b']*4
    elif case=='two_pairs':a=a[:4].copy()
    elif case=='zero_library':a.layers['counts']=a.layers['counts'].toarray();a.layers['counts'][0]=0
    elif case=='wrong_unit':request['inputs']['matrix']['unit']='read'
    elif case=='absent_contrast':request['parameters']['contrast']['numerator']='missing'
    a.write_h5ad(folder/'counts.h5ad');request['inputs']['matrix']['sha256']=sha256(folder/'counts.h5ad')
    if code:
        with pytest.raises(BioPackError) as error:validate_inputs(request,folder)
        assert error.value.code==code
    else:
        _,data=validate_inputs(request,folder)
        assert data['matrix'][0].shape==(8,500)


def test_registered_adapter_resource_provenance():
    actual=auxiliary_checksums({'package':'edgeR','adapter_auxiliary_files':['biopack/paired_edger.R']})
    assert actual=={'paired_edger.R':sha256(ROOT/'biopack/paired_edger.R')}
    assert auxiliary_checksums({'package':'edgeR'})=={'edger.R':sha256(ROOT/'biopack/edger.R')}
    with pytest.raises(BioPackError) as error:
        auxiliary_checksums({'package':'edgeR','adapter_auxiliary_files':['../outside.R']})
    assert error.value.code=='E_PATH'


def test_reference_selection_requires_pinned_files(tmp_path):
    py=tmp_path/'reference.py';r=tmp_path/'reference.R'
    py.write_text('# fixture');r.write_text('# fixture')
    protocol={'scripts':{'python':str(py),'r':str(r)},'files':{str(py):sha256(py),str(r):sha256(r)}}
    assert reference_scripts(protocol)=={'python':py,'r':r}
    unpinned=copy.deepcopy(protocol);unpinned['files'].pop(str(r))
    with pytest.raises(BioPackError):reference_scripts(unpinned)
    py.write_text('# changed after freeze')
    with pytest.raises(BioPackError):reference_scripts(protocol)

import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import anndata as ad
import pytest
from biopack.common import BioPackError,sha256
from biopack.validation import validate_inputs
from atac_make_examples import make_example


def example(root):
    r=make_example(root);r['contract_id']='dimensionality_reduction/atac_binary_embedding@1.0.0'
    p=root/'counts.h5ad';a=ad.read_h5ad(p);a.X.data[:]=1
    fields=dict(semantic_type='atac_region_presence',scale='binary',unit='region_presence',
        counting_rule='region_has_at_least_one_observed_count',source_counting_unit='insertion',binarization='observed_count_greater_than_zero')
    r['inputs']['matrix'].update(fields);a.uns['biopack'].update(fields);a.write_h5ad(p);r['inputs']['matrix']['sha256']=sha256(p)
    return r,p,a


def test_presence_preserves_genomic_identity(tmp_path):
    req,_,_=example(tmp_path);_,data=validate_inputs(req,tmp_path)
    assert set(data['matrix'][1].data)=={1}


@pytest.mark.parametrize('mutation,code',[('magnitude','E_SCALE'),('source_unit','E_SEMANTICS'),('predicted','E_SCHEMA')])
def test_wrong_binary_semantics_are_rejected(tmp_path,mutation,code):
    req,p,a=example(tmp_path)
    if mutation=='magnitude':a.X.data[0]=2
    if mutation=='source_unit':a.uns['biopack']['source_counting_unit']='fragment'
    if mutation=='predicted':req['inputs']['matrix']['evidence_kind']='predicted'
    a.write_h5ad(p);req['inputs']['matrix']['sha256']=sha256(p)
    with pytest.raises(BioPackError) as exc:validate_inputs(req,tmp_path)
    assert exc.value.code==code

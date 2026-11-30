from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
from biopack.common import BioPackError,sha256
from test_atac_binary import example
import experiment_onboarding as harness
import experiment_reader as reader
import experiment_supervisor as supervisor


def test_off_reader_preserves_checksum_and_omits_scientific_check(tmp_path):
    req,p,a=example(tmp_path);a.X.data[0]=3;a.write_h5ad(p);req['inputs']['matrix']['sha256']=sha256(p)
    from biopack.validation import validate_inputs
    with pytest.raises(BioPackError):validate_inputs(req,tmp_path)
    _,loaded=reader.inputs(req,tmp_path);assert loaded['matrix'][1].data[0]==3
    req['inputs']['matrix']['sha256']='0'*64
    with pytest.raises(BioPackError) as exc:reader.inputs(req,tmp_path)
    assert exc.value.code=='E_CHECKSUM'


def test_patch_is_restored_after_exception():
    import biopack.validation as v
    import biopack.execution as e
    before=(v.validate_inputs,v.validate_output,e.validate_inputs,e.validate_output)
    with pytest.raises(RuntimeError):
        with harness.schema_only(True):
            assert v.validate_inputs is reader.inputs
            raise RuntimeError('isolated experiment')
    assert before==(v.validate_inputs,v.validate_output,e.validate_inputs,e.validate_output)


@pytest.mark.parametrize('environment',['inherited','isolated'])
def test_native_sif_and_oci_use_same_experimental_wrapper(tmp_path,monkeypatch,environment):
    def fake(ctx,*args):
        ctx.mkdir();(ctx/'Dockerfile').write_text('FROM pinned\nCOPY . /opt/biopack/\nUSER 65532:65532\nENTRYPOINT ["biotool"]\n')
        (ctx/'frozen-rule.py').write_text('unchanged')
        return {'tool_id':'example'}
    monkeypatch.setattr(harness,'make_context',fake)
    ctx=tmp_path/'context';harness.experimental_context(ctx,{}, {}, {}, 'pinned',{'target':{'python_environment':environment}},'generic_agent')
    assert (ctx/'frozen-rule.py').read_text()=='unchanged'
    assert ('/opt/biopack-env/bin/biotool' if environment=='isolated' else '/usr/local/bin/biotool') in (ctx/'Dockerfile').read_text()
    assert 'experiment_reader.py' in (ctx/'experiment-biotool').read_text()


def test_timeout_cleanup_refuses_mismatched_container_label(monkeypatch):
    import json
    responses=iter(['abc\n',json.dumps([{'Id':'abc','Config':{'Labels':{'biopack.console.job':'another-job'}}}])])
    monkeypatch.setattr(supervisor.process,'check_output',lambda *a,**kw:next(responses))
    with pytest.raises(BioPackError,match='ownership'):supervisor.owned_containers('this-job')


def test_exhausted_wall_stops_next_stage():
    with pytest.raises(BioPackError) as exc:harness.remaining(0,30)
    assert exc.value.code=='E_EXPERIMENT_BUDGET'

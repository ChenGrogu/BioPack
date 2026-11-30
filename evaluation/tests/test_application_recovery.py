import copy
import pytest
from biopack.common import BioPackError, sha256
from evaluation.formal_application_verify import recovery_keys


def test_recovery_selects_failures_and_refuses_changed_evidence(tmp_path):
    request=tmp_path/'request.json';request.write_text('{}')
    report=dict(protocol_sha256='p',packaging_state_sha256='s',expected_scanpy='1.9.6',status='incomplete',runs=[
        dict(request=str(request),request_sha256=sha256(request),contract_id='t/p@1.0.0',runtime=r,status=state)
        for r,state in [('docker','passed'),('singularity','failed')]])
    assert recovery_keys(report,'p','s','1.9.6')=={('t/p@1.0.0',sha256(request),'singularity')}
    for key,val in [('protocol_sha256','other'),('packaging_state_sha256','other'),('expected_scanpy','1.9.1'),('status','running')]:
        bad=copy.deepcopy(report);bad[key]=val
        with pytest.raises(BioPackError):recovery_keys(bad,'p','s','1.9.6')
    request.write_text('{"changed":true}')
    with pytest.raises(BioPackError,match='Recovery request changed'):recovery_keys(report,'p','s','1.9.6')

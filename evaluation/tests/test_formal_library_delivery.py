import copy
import pytest
from biopack.common import BioPackError
from evaluation.formal_library_delivery import accepted_initial_rows


def rows():
    return [dict(method='m',image_id='sha256:i',dataset=d,runtime=r,
        execution_status='passed',status='passed_byte_integrity')
        for d in ('d1','d2','d3') for r in ('docker','singularity-helper')]


def test_earlier_failure_is_preserved_without_discarding_accepted_runs():
    data=rows()+[dict(method='m',execution_status='failed',status='not_audited_failed_execution')]
    before=copy.deepcopy(data)
    assert len(accepted_initial_rows(data,'m','sha256:i'))==6
    assert data==before


@pytest.mark.parametrize('problem',['missing','repeated','wrong_image','unverified_pass'])
def test_incomplete_or_changed_evidence_cannot_enter_library(problem):
    data=rows()
    if problem=='missing':data.pop()
    elif problem=='repeated':data[-1]=dict(data[0])
    elif problem=='wrong_image':data[-1]['image_id']='other'
    else:data[-1]['status']='not_audited'
    with pytest.raises(BioPackError):accepted_initial_rows(data,'m','sha256:i')

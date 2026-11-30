import pytest
from biopack.common import BioPackError
from evaluation.formal_application_summary import unique_successes


def test_retries_do_not_expand_denominator_or_hide_failures():
    row=dict(contract_id='a/b@1.0.0',request_sha256='123',runtime='docker')
    expected={('a/b@1.0.0','123','docker')}
    reports=[('first',dict(status='incomplete',runs=[dict(row,status='failed',error='storage')])),
             ('second',dict(status='passed',runs=[dict(row,status='passed'),dict(row,status='passed')]))]
    passed,attempts=unique_successes(reports,expected)
    assert len(passed)==1 and len(attempts)==3 and attempts[0]['error']=='storage'
    with pytest.raises(BioPackError):unique_successes(reports,set())
    with pytest.raises(BioPackError):unique_successes([('active',dict(status='running',runs=[]))],expected)

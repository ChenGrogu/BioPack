import pytest
from evaluation.fragment_stream_audit import rows_audit


def test_fragment_audit_counts_records_not_duplicate_support_and_retains_boundaries():
    lines=['# producer=test\n','chr1\t0\t147\ta\t8\n','chr1\t0\t148\ta\t1\n',
           'chr1\t1\t147\ta\t2\n','chr1\t2\t296\ta\t1\n','chr2\t0\t1\tbackground\t1\n']
    result,counts=rows_audit(lines,['a'])
    assert result['total_records']==5
    assert counts['a']==[4,12,1,1]


@pytest.mark.parametrize('lines',[
    ['chr1\t2\t3\ta\t1\n','chr1\t1\t2\ta\t1\n'],
    ['chr1\t0\t2\ta\t1\n','chr1\t0\t2\ta\t2\n'],
    ['chr1\t0\t2\ta\t1\n','chr2\t0\t2\ta\t1\n','chr1\t3\t4\ta\t1\n'],
    ['chr1\t0\t0\ta\t1\n'], ['chr1\t0\t2\ta\t0\n'],
    ['chr1\t0\t2\tunknown\t1\n'], ['chr1\t0.5\t2\ta\t1\n']])
def test_fragment_audit_rejects_content_faults(lines):
    with pytest.raises(ValueError):rows_audit(lines,['a'])

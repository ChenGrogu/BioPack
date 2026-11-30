"""Scientific boundary fixtures only, not synthetic analysis evidence."""
import copy
import pytest
from biopack.common import BioPackError,sha256
from biopack.coverage_signal import validate_output,UNIT,COLUMNS


def case(tmp_path,rows=None):
    req={'inputs':{'alignment':{'sample_id':'s1','assembly':'GRCh38','included_chromosomes':['chr1','chr2']}},'parameters':{'bin_size':10}}
    loaded={'genome_sizes':{'sizes':{'chr1':25,'chr2':20}}}
    rows=rows or [('s1','chr1',0,20,3,UNIT,'GRCh38'),('s1','chr1',20,25,0,UNIT,'GRCh38'),('s1','chr2',0,20,1,UNIT,'GRCh38')]
    p=tmp_path/'coverage.tsv';p.write_text('\t'.join(COLUMNS)+'\n'+'\n'.join('\t'.join(map(str,r)) for r in rows)+'\n')
    return req,loaded,{'path':'coverage.tsv','sha256':sha256(p)},p


def test_full_partition_and_merged_equal_bins(tmp_path):
    r,l,o,_=case(tmp_path);assert validate_output(r,l,o,tmp_path)


@pytest.mark.parametrize('kind',['gap','overlap','truncated','wrong_bin','wrong_sample','wrong_assembly','fragment_unit','negative','fractional','nonfinite','missing_chrom','reversed_chrom','duplicate'])
def test_reject_wrong_coverage_meaning_or_domain(tmp_path,kind):
    rows=[['s1','chr1',0,20,3,UNIT,'GRCh38'],['s1','chr1',20,25,0,UNIT,'GRCh38'],['s1','chr2',0,20,1,UNIT,'GRCh38']]
    if kind=='gap':rows[1][2]=21
    elif kind=='overlap':rows[1][2]=10
    elif kind=='truncated':rows[-1][3]=10
    elif kind=='wrong_bin':rows[0][3]=15;rows[1][2]=15
    elif kind=='wrong_sample':rows[1][0]='s2'
    elif kind=='wrong_assembly':rows[1][6]='GRCh37'
    elif kind=='fragment_unit':rows[1][5]='paired_fragment'
    elif kind=='negative':rows[1][4]=-1
    elif kind=='fractional':rows[1][4]=0.1
    elif kind=='nonfinite':rows[1][4]='nan'
    elif kind=='missing_chrom':rows=rows[:-1]
    elif kind=='reversed_chrom':rows=rows[::-1]
    elif kind=='duplicate':rows.insert(1,rows[0])
    r,l,o,_=case(tmp_path,rows)
    with pytest.raises(BioPackError):validate_output(r,l,o,tmp_path)


def test_changed_bytes_rejected(tmp_path):
    r,l,o,p=case(tmp_path);p.write_text(p.read_text().replace('\t3\t','\t4\t'))
    with pytest.raises(BioPackError,match='checksum'):validate_output(r,l,o,tmp_path)

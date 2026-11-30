"""BAM structure rejection tests; synthetic headers are never analysis evidence."""
import gzip
import struct
import zlib
import pytest
from biopack.atac_bam import inspect_bam,EOF
from biopack.common import BioPackError


def bam(path, *, rid=0, pos=1, tail=True):
    h=b'@HD\tVN:1.6\tSO:coordinate\n@SQ\tSN:chr1\tLN:100\n'
    header=b'BAM\x01'+struct.pack('<i',len(h))+h+struct.pack('<ii',1,5)+b'chr1\0'+struct.pack('<i',100)
    # One mapped proper paired primary record, minimal sequence/CIGAR.
    rec=struct.pack('<iiIIiiii',rid,pos,(30<<8)|2,(99<<16)|1,1,0,5,5)+b'q\0'+struct.pack('<I',16)+b'\x10\x20'
    data=header+struct.pack('<i',len(rec))+rec
    compressor=zlib.compressobj(wbits=-15);body=compressor.compress(data)+compressor.flush()
    block=b'\x1f\x8b\x08\x04'+b'\x00'*4+b'\x00\xff'+struct.pack('<H',6)+b'BC'+struct.pack('<HH',2,len(body)+25)+body+struct.pack('<II',zlib.crc32(data),len(data))
    path.write_bytes(block+(EOF if tail else b''))


def test_bam_header_probe(tmp_path):
    p=tmp_path/'a.bam';bam(p);r=inspect_bam(p)
    assert r['references']=={'chr1':100} and r['probes'][0]['mapq']==30


@pytest.mark.parametrize('kwargs',[{'rid':2},{'pos':101},{'tail':False}])
def test_malformed_or_truncated_bam_rejected(tmp_path,kwargs):
    p=tmp_path/'a.bam';bam(p,**kwargs)
    with pytest.raises(BioPackError):inspect_bam(p)


def test_ordinary_gzip_is_not_bgzf(tmp_path):
    p=tmp_path/'fake.bam';p.write_bytes(gzip.compress(b'BAM\x01')+EOF)
    with pytest.raises(BioPackError,match='BGZF'):inspect_bam(p)

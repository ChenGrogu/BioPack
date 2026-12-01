"""Compare every original bedGraph interval against adapter coverage, without densifying."""
from pathlib import Path
import csv,json,math

def native_rows(path,chromosomes):
    # Upstream follows BAM chromosome order; spool one chromosome at a time in
    # memory as interval records, never expand genomic bins or reads.
    groups={c:[] for c in chromosomes}
    with Path(path).open() as stream:
        for line in stream:
            c,s,e,v=line.rstrip().split('\t');v=float(v)
            assert math.isfinite(v) and v>=0 and v.is_integer()
            if c in groups:groups[c].append((int(s),int(e),v))
            else:assert v==0, 'Nonzero undeclared reference chromosome'
    for c in sorted(groups):
        assert groups[c], 'Missing original chromosome'
        for s,e,v in groups[c]:yield c,s,e,v

def adapted_rows(path,request):
    with Path(path).open() as stream:
        for r in csv.DictReader(stream,delimiter='\t'):
            assert r['sample_id']==request['inputs']['alignment']['sample_id']
            assert r['unit']=='aligned_read_overlap_per_bin'
            yield r['chrom'],int(r['start']),int(r['end']),float(r['value'])

def compare(output,reference,request):
    req=json.loads(Path(request).read_text());a=iter(adapted_rows(Path(output)/'coverage.tsv',req));b=iter(native_rows(Path(reference)/'native.bedGraph',req['inputs']['alignment']['included_chromosomes']))
    ra=next(a,None);rb=next(b,None);n=0;bases=0
    while ra is not None and rb is not None:
        assert ra[0]==rb[0] and ra[1]==rb[1], 'Original/adapter coordinate mismatch'
        assert ra[3]==rb[3], 'Original/adapter read coverage mismatch'
        end=min(ra[2],rb[2]);assert end>ra[1];bases+=end-ra[1];n+=1
        ra=next(a,None) if end==ra[2] else (ra[0],end,ra[2],ra[3])
        rb=next(b,None) if end==rb[2] else (rb[0],end,rb[2],rb[3])
    assert ra is None and rb is None, 'Incomplete original/adapter coverage'
    return dict(status='passed',comparison='Every covered interval and raw aligned-read count exactly equal; segmentation may differ',interval_comparisons=n,genomic_bases_compared=bases,tolerance=0)

"""New requests for the declared complete primary-nuclear chromosome domain."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require
from biopack.validation import validate_inputs


def main():
    study=Path('D:/BioPack/formal-study-20261125');prep=study/'bulk-atac-primary-run-02/data'
    report=read_json(prep/'report.json');require(report['status']=='passed','E_UPSTREAM','Wait for full primary BAM preparation')
    out=study/'bulk-atac-requests-02';out.mkdir(exist_ok=False);rows=[]
    for r in report['runs']:
        name=r['file_id'];request=read_json(study/'bulk-atac-requests-01'/(name+'.json'))
        d=request['inputs']['alignment'];path=prep/name/(name+'.primary.bam')
        d.update(path=str(path),sha256=r['sha256'],included_chromosomes=r['included_chromosomes'],
            source_version=d['source_version']+':primary-nuclear:'+r['sha256'],
            filtering_source=d['filtering_source']+' Full samtools whole-chromosome inclusion (chr1-22/X/Y), with all reads on these chromosomes retained. Full source and result flagstat verify proper same-chromosome pairs. No random/depth/MAPQ subsampling, additional deduplication or Tn5 shift; exact excluded alignment count in preparation report.')
        p=out/(name+'.json');write_json(p,request);row=dict(file_id=name,request=str(p),request_sha256=sha256(p),status='not_run',
            source_alignment_count=r['source_alignment_count'],retained_alignment_count=r['retained_alignment_count'],excluded_alignment_count=r['excluded_alignment_count'],input_receipt_sha256=sha256(prep/'report.json'))
        try:_,loaded=validate_inputs(request,p.parent);del loaded;row['status']='passed'
        except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_VALIDATION'),error=str(exc))
        rows.append(row);write_json(out/'report.json',dict(status='running',runs=rows));print(name,row['status'],flush=True)
    write_json(out/'report.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,
        prior_request_attempt='bulk-atac-requests-01: rejected undeclared human reference chrEBV',scope='All alignments on complete primary nuclear chromosomes; no random/minidata sampling. Culture bioreplicates, not independent human donors.',method_analysis='not_run'))


if __name__=='__main__':main()

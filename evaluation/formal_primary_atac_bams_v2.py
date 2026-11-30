"""Attempt 02: identical full primary-chromosome filtering, SSD staging transport.

All chr1..chr22/X/Y alignments are retained, without MAPQ or depth subsampling.
The source full-file QC must show proper pairs on the same chromosome so this
whole-chromosome operation cannot silently orphan a mate. No Tn5 shift is made.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import threading
import shutil
import time


def main(study,output,work):
    work.mkdir(exist_ok=True,parents=True)
    output.mkdir(exist_ok=False);sizes=dict(x.split() for x in (study/'bulk-atac-reference-01/hg38.chrom.sizes').read_text().splitlines())
    primary=['chr'+str(i) for i in range(1,23)]+['chrX','chrY'];bed=output/'whole_primary_chromosomes.bed'
    bed.write_text(''.join(f'{c}\t0\t{sizes[c]}\n' for c in primary));rows=[]
    for name in ('ENCFF128WZG','ENCFF534DCE','ENCFF415FEC','ENCFF646NWY'):
        folder=output/name;folder.mkdir();start=time.monotonic();row=dict(file_id=name,status='not_run',scientific_operation='Restrict to complete primary nuclear chromosomes, no random/downsampling/MAPQ filtering or Tn5 shift')
        source=study/'bulk-atac-downloads-02'/(name+'.bam');final=folder/(name+'.primary.bam');partial=work/(name+'.partial.bam');delivery_partial=folder/(name+'.partial.bam')
        try:
            assert shutil.disk_usage(work).free>source.stat().st_size+4*1024**3,'Insufficient SSD staging space; do not partially fill project drive'
            audit=json.loads((study/'bulk-atac-inspection-02/report.json').read_text());a=next(r for r in audit['runs'] if r['file_id']==name and r['status']=='passed')
            stats=a['flagstat']['QC-passed reads'];assert stats['total']==stats['properly paired']==stats['primary'] and stats['with mate mapped to a different chr']==stats['duplicates']==0,'Source pairing/duplicate declaration fails full audit'
            assert a['flagstat']['QC-failed reads']['total']==0,'Unmodeled QC-failed alignments'
            (folder/'input-audit.snapshot.json').write_text(json.dumps(a,indent=2))
            cmd=['samtools','view','--no-PG','-@','2','-b','-L',str(bed),'-'];qc=['samtools','flagstat','-@','1','-O','json','-']
            row.update(command=cmd,output_qc_command=qc,source_sha256=a['source_sha256'],source_alignment_count=stats['total'])
            errors=[];input_hash=hashlib.sha256();output_hash=hashlib.sha256();n=0
            with (folder/'filter.stderr.log').open('w') as err,(folder/'flagstat.json').open('w') as qout,(folder/'flagstat.stderr.log').open('w') as qerr:
                filt=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err)
                counter=subprocess.Popen(qc,stdin=subprocess.PIPE,stdout=qout,stderr=qerr)
                def feed():
                    try:
                        with source.open('rb',buffering=8*1024**2) as f:
                            while b:=f.read(8*1024**2):filt.stdin.write(b);input_hash.update(b)
                        filt.stdin.close()
                    except Exception as exc:errors.append(str(exc))
                    finally:
                        if not filt.stdin.closed:
                            try:filt.stdin.close()
                            except Exception as exc:errors.append(str(exc))
                thread=threading.Thread(target=feed,daemon=True);thread.start()
                try:
                    with partial.open('wb',buffering=8*1024**2) as stream:
                        while b:=filt.stdout.read(8*1024**2):stream.write(b);output_hash.update(b);n+=len(b);counter.stdin.write(b)
                    counter.stdin.close();thread.join(timeout=60);assert not thread.is_alive() and not errors,errors
                    assert filt.wait()==counter.wait()==0,'Native filtering/QC failed'
                finally:
                    for p in (filt,counter):
                        if p.poll() is None:p.kill();p.wait()
            assert input_hash.hexdigest()==a['source_sha256'],'Source bytes changed during filtering'
            retained=json.loads((folder/'flagstat.json').read_text())['QC-passed reads']
            assert retained['total']==retained['properly paired']==retained['primary'] and retained['total']%2==0 and retained['with mate mapped to a different chr']==retained['duplicates']==0,'Filtering did not preserve complete pairs'
            subprocess.run(['samtools','quickcheck','-v',str(partial)],check=True)
            # Avoid concurrent reading/writing on the same external data drive.
            # Stage one complete BAM on SSD, then copy with a second full hash.
            delivered_hash=hashlib.sha256()
            with partial.open('rb',buffering=8*1024**2) as src,delivery_partial.open('wb',buffering=8*1024**2) as dst:
                while b:=src.read(8*1024**2):dst.write(b);delivered_hash.update(b)
            assert delivered_hash.hexdigest()==output_hash.hexdigest() and delivery_partial.stat().st_size==n,'Delivered BAM differs'
            delivery_partial.rename(final)
            assert partial.parent.resolve()==work.resolve(),'Stage cleanup boundary'
            partial.unlink()
            row['transport']='One full BAM staged on SSD, then independently hashed whole-file copy to data drive; no scientific change'
            row.update(status='passed',output=str(final),sha256=output_hash.hexdigest(),size_bytes=n,retained_alignment_count=retained['total'],retained_fragments=retained['total']//2,excluded_alignment_count=stats['total']-retained['total'],included_chromosomes=primary)
        except Exception as exc:row.update(status='failed',error=str(exc))
        row['elapsed_seconds']=time.monotonic()-start;rows.append(row);(output/'report.json').write_text(json.dumps(dict(status='running',runs=rows),indent=2));print(name,row['status'],flush=True)
    (output/'report.json').write_text(json.dumps(dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,no_random_subsampling=True),indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--study',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args();main(a.study,a.output,a.work)

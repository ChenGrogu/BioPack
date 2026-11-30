"""Same native BAM QC through a buffered byte stream; avoids tiny WSL reads.

No alignment filtering, subsampling or statistical change. The SHA256 is measured
over all input bytes while feeding samtools flagstat, instead of a second scan.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time


def main(source,reference,output):
    output.mkdir(exist_ok=False);sizes=dict(line.split() for line in reference.read_text().splitlines());primary=['chr'+str(i) for i in range(1,23)]+['chrX','chrY'];rows=[]
    for name in ('ENCFF128WZG','ENCFF534DCE','ENCFF415FEC','ENCFF646NWY'):
        bam=source/(name+'.bam');folder=output/name;folder.mkdir();start=time.monotonic();row=dict(file_id=name,path=str(bam),status='started',statistical_scope='Alignment-level observed QC; not fragment-count validation or independent donor count',transport='Whole file via 8 MiB buffered pipe; no scientific filtering')
        try:
            q=subprocess.run(['samtools','quickcheck','-v',str(bam)],capture_output=True,text=True);(folder/'quickcheck.stderr.log').write_text(q.stderr);assert q.returncode==0,'BAM header/EOF check failed'
            header=subprocess.check_output(['samtools','view','-H',str(bam)],text=True);(folder/'header.sam').write_text(header);lengths={}
            for line in header.splitlines():
                if line.startswith('@SQ\t'):
                    tags=dict(f.split(':',1) for f in line.split('\t')[1:]);lengths[tags['SN']]=int(tags['LN'])
            assert all(lengths.get(c)==int(sizes[c]) for c in primary),'GRCh38 primary length conflict'
            digest=hashlib.sha256();n=0;cmd=['samtools','flagstat','-@','2','-O','json','-'];row['command']=cmd
            with (folder/'flagstat.json').open('w') as out,(folder/'flagstat.stderr.log').open('w') as err:
                p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=out,stderr=err)
                try:
                    with bam.open('rb',buffering=8*1024**2) as stream:
                        while block:=stream.read(8*1024**2):p.stdin.write(block);digest.update(block);n+=len(block)
                    p.stdin.close();assert p.wait()==0,'Native flagstat failed'
                finally:
                    if p.poll() is None:p.kill();p.wait()
            assert n==bam.stat().st_size,'Incomplete byte stream'
            row.update(status='passed',source_sha256=digest.hexdigest(),bytes_read=n,reference_sha256=hashlib.sha256(reference.read_bytes()).hexdigest(),primary_assembly_length_check='passed',flagstat=json.loads((folder/'flagstat.json').read_text()))
        except Exception as exc:row.update(status='failed',error=str(exc))
        row['elapsed_seconds']=time.monotonic()-start;rows.append(row);(output/'report.json').write_text(json.dumps(dict(status='running',runs=rows),indent=2));print(name,row['status'],round(row['elapsed_seconds'],1),flush=True)
    (output/'report.json').write_text(json.dumps(dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,source_reads_not_subsampled=True,peak_calling='not_run'),indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--reference',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();main(a.source,a.reference,a.output)

"""Whole-source BAM integrity/statistics using native samtools, inside a container."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while b:=f.read(1048576):h.update(b)
    return h.hexdigest()


def main(source,reference,output):
    output.mkdir(exist_ok=False);sizes=dict(line.split() for line in reference.read_text().splitlines());primary=['chr'+str(i) for i in range(1,23)]+['chrX','chrY']
    rows=[]
    for name in ('ENCFF128WZG','ENCFF534DCE','ENCFF415FEC','ENCFF646NWY'):
        bam=source/(name+'.bam');folder=output/name;folder.mkdir();start=time.monotonic();row=dict(file_id=name,path=str(bam),status='started',statistical_scope='Alignment-level observed QC, not independent biological sample count or fragment-count validation')
        try:
            check=subprocess.run(['samtools','quickcheck','-v',str(bam)],capture_output=True,text=True);row['quickcheck_returncode']=check.returncode
            (folder/'quickcheck.stderr.log').write_text(check.stderr);assert check.returncode==0,'BAM header/EOF check failed'
            header=subprocess.check_output(['samtools','view','-H',str(bam)],text=True);(folder/'header.sam').write_text(header)
            lengths={}
            for line in header.splitlines():
                if line.startswith('@SQ\t'):
                    tags=dict(field.split(':',1) for field in line.split('\t')[1:]);lengths[tags['SN']]=int(tags['LN'])
            assert all(lengths.get(chrom)==int(sizes[chrom]) for chrom in primary),'GRCh38 primary chromosome identity mismatch'
            with (folder/'flagstat.json').open('w') as out,(folder/'flagstat.stderr.log').open('w') as err:
                subprocess.run(['samtools','flagstat','-@','2','-O','json',str(bam)],stdout=out,stderr=err,check=True)
            row.update(status='passed',source_sha256=sha(bam),reference_sha256=sha(reference),primary_assembly_length_check='passed',header_sha256=sha(folder/'header.sam'),flagstat_sha256=sha(folder/'flagstat.json'),flagstat=json.loads((folder/'flagstat.json').read_text()))
        except Exception as exc:row.update(status='failed',error=str(exc))
        row['elapsed_seconds']=time.monotonic()-start;rows.append(row);(output/'report.json').write_text(json.dumps(dict(status='running',runs=rows),indent=2));print(name,row['status'],flush=True)
    (output/'report.json').write_text(json.dumps(dict(status='passed' if all(x['status']=='passed' for x in rows) else 'incomplete',runs=rows,source_reads_not_subsampled=True,peak_calling='not_run'),indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--reference',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();main(a.source,a.reference,a.output)

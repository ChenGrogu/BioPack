"""Direct original featureCounts reference; no BioPack/adapter imports."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        while b:=f.read(8*1024**2):h.update(b)
    return h.hexdigest()


def main(request,bam,bed,output):
    req=json.loads(request.read_text());output.mkdir(exist_ok=True)
    assert sha(bam)==req['inputs']['alignment']['sha256']
    assert sha(bed)==req['inputs']['regions']['sha256']
    v=subprocess.run(['featureCounts','-v'],capture_output=True,text=True,check=True)
    assert 'featureCounts v2.0.8' in v.stdout+v.stderr
    with bed.open() as source,(output/'native.saf').open('w',newline='') as dest:
        writer=csv.writer(dest,delimiter='\t');writer.writerow(['GeneID','Chr','Start','End','Strand'])
        for row in csv.reader(source,delimiter='\t'):
            chrom,start,end,identity=row;writer.writerow([identity,chrom,int(start)+1,int(end),'.'])
    cmd=['featureCounts','-F','SAF','-a',str(output/'native.saf'),'-o',str(output/'reference.tsv'),
         '-p','--countReadPairs','-M','--primary','-O','-s','0','-Q','0','--minOverlap','1',
         '-T',str(req['execution']['cpus']),str(bam)]
    with (output/'native.log').open('w') as log:subprocess.run(cmd,check=True,stdout=log,stderr=subprocess.STDOUT,cwd='/work')
    (output/'receipt.json').write_text(json.dumps(dict(status='passed',native_version='2.0.8',command=cmd,
        request_sha256=sha(request),bam_sha256=sha(bam),regions_sha256=sha(bed),script_sha256=sha(__file__),
        counts_sha256=sha(output/'reference.tsv'),summary_sha256=sha(output/'reference.tsv.summary'),
        independent_original_call=True),indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('request',type=Path);p.add_argument('bam',type=Path);p.add_argument('bed',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();main(a.request,a.bam,a.bed,a.output)

"""Explicit overlap-only union of complete native narrowPeak sets in a container."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        while b:=stream.read(1024**2):h.update(b)
    return h.hexdigest()


def main(manifest,output):
    doc=json.loads(manifest.read_text());source=[]
    for item in doc['sources']:
        p=Path(item['container_path']);assert sha(p)==item['sha256']
        with p.open() as f:
            for row in csv.reader(f,delimiter='\t'):
                assert len(row)==10
                source.append((row[0],int(row[1]),int(row[2]),item['sample_id']+'|'+row[3]))
    assert source and len({x[3] for x in source})==len(source)
    source.sort(key=lambda x:(x[0],x[1],x[2],x[3]))
    with (output/'source_peaks.bed').open('w',newline='') as f:
        csv.writer(f,delimiter='\t',lineterminator='\n').writerows(source)
    with (output/'merged.coordinates.bed').open('w') as f:
        subprocess.run(['bedtools','merge','-d','-1','-i',str(output/'source_peaks.bed')],check=True,stdout=f)
    regions=[]
    for line in (output/'merged.coordinates.bed').read_text().splitlines():
        c,s,e=line.split('\t');identity=doc['assembly']+':'+c+':'+s+'-'+e
        regions.append((c,int(s),int(e),identity))
    with (output/'regions.bed').open('w',newline='') as f:
        csv.writer(f,delimiter='\t',lineterminator='\n').writerows(regions)
    with (output/'source_to_region.bed').open('w') as f:
        subprocess.run(['bedtools','intersect','-a',str(output/'source_peaks.bed'),'-b',str(output/'regions.bed'),'-wa','-wb'],check=True,stdout=f)
    links=[]
    for line in (output/'source_to_region.bed').read_text().splitlines():
        fields=line.split('\t');assert len(fields)==8
        assert fields[0]==fields[4] and int(fields[1])>=int(fields[5]) and int(fields[2])<=int(fields[6])
        sample,peak=fields[3].split('|',1);links.append((fields[7],sample,peak))
    assert len(links)==len(source) and len({(r[1],r[2]) for r in links})==len(source)
    with (output/'source_mapping.tsv').open('w',newline='') as f:
        writer=csv.writer(f,delimiter='\t',lineterminator='\n');writer.writerow(['region_id','source_sample_id','source_peak_id']);writer.writerows(links)
    (output/'receipt.json').write_text(json.dumps(dict(status='passed',assembly=doc['assembly'],
        native_version=subprocess.check_output(['bedtools','--version'],text=True).strip(),source_peak_count=len(source),
        region_count=len(regions),rule='overlap_only_not_bookended',region_set_version='sha256:'+sha(output/'regions.bed'),
        files={name:sha(output/name) for name in ['regions.bed','source_mapping.tsv','source_peaks.bed']},
        selection='All peaks from listed complete inputs; no independent selection/empirical FDR claim',
        script_sha256=sha(__file__)),indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('manifest',type=Path);p.add_argument('output',type=Path)
    args=p.parse_args();main(args.manifest,args.output)

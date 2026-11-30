"""Download a bounded, source-recorded scRNA development dataset and method evidence.

Retrieved third-party code is evidence only; this script never executes it.
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import time
import urllib.request
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.experimenthub import resolve_resource

SOURCES={
    'muraro-counts.tsv.gz':'https://ftp.ncbi.nlm.nih.gov/geo/series/GSE85nnn/GSE85241/suppl/GSE85241_cellsystems_dataset_4donors_updated.csv.gz',
    'muraro-processing.Rmd':'https://raw.githubusercontent.com/LTLA/scRNAseq/c47ea394f4bbfe35f58909a91cffa617c072b552/scripts/muraro-pancreas-2016/2023-12-19.Rmd',
    'muraro-metadata.csv':'https://raw.githubusercontent.com/LTLA/scRNAseq/c47ea394f4bbfe35f58909a91cffa617c072b552/inst/extdata/2.0.0/metadata-muraro-pancreas.csv',
    'geo-family.soft.gz':'https://ftp.ncbi.nlm.nih.gov/geo/series/GSE85nnn/GSE85241/soft/GSE85241_family.soft.gz',
    'SingleR_2.8.0.tar.gz':'https://bioconductor.posit.co/packages/3.20/bioc/src/contrib/SingleR_2.8.0.tar.gz',
    'scmap_1.28.0.tar.gz':'https://bioconductor.posit.co/packages/3.20/bioc/src/contrib/scmap_1.28.0.tar.gz',
}


def fetch(folder,catalog):
    folder=Path(folder).resolve();folder.mkdir(parents=True,exist_ok=True)
    manifest=folder/'downloads.json'
    if manifest.exists():raise FileExistsError('Use a new download directory; preserve prior attempts')
    resource=resolve_resource(catalog,'EH2693',expected_path='scRNAseq/muraro-pancreas/2.0.0/coldata.rds',expected_class='DataFrame',expected_species='Homo sapiens')
    (folder/'resource-resolution.json').write_text(json.dumps(resource,indent=2),encoding='utf-8')
    rows=[]
    for name,url in {**SOURCES,'muraro-coldata.rds':resource['source_url']}.items():
        path=folder/name
        if path.exists():raise FileExistsError(path)
        start=time.monotonic();row={'name':name,'source_url':url,'path':str(path),'status':'failed'}
        try:
            digest=hashlib.sha256();size=0
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'BioPack-public-research/0.8'}),timeout=60) as stream,path.open('xb') as out:
                row.update(final_url=stream.url,etag=stream.headers.get('ETag'),last_modified=stream.headers.get('Last-Modified'))
                while chunk:=stream.read(1024*1024):
                    size+=len(chunk)
                    if size>100*1024*1024:raise ValueError('Download exceeds 100 MiB source budget')
                    out.write(chunk);digest.update(chunk)
            row.update(status='passed',sha256=digest.hexdigest(),size_bytes=size)
        except Exception as exc:row['error']=str(exc)
        row.update(retrieved_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),elapsed_seconds=time.monotonic()-start)
        rows.append(row);manifest.write_text(json.dumps({'files':rows},indent=2),encoding='utf-8')
        print(name,row['status'],row.get('size_bytes'),flush=True)
    return {'files':rows}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--catalog',required=True);a=p.parse_args();fetch(a.output,a.catalog)

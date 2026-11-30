"""Append-only execution evidence: never prefill pass rates."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import argparse
import datetime
import anndata as ad
from biopack.common import ROOT,write_json,read_json,sha256
from biopack.execution import run
from evaluation.make_fixtures import request
from evaluation.fetch_real_data import descriptor

def main():
    p=argparse.ArgumentParser(); p.add_argument('--runtime',default='local'); args=p.parse_args()
    batch=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ'); folder=ROOT/'artifacts/runs'/batch; evidence=[]
    cases=[('scanpy-qc','examples/data/real/scrna-qc.json','real_subset'),('scanpy-normalize','examples/data/real/scrna-normalize.json','real_subset'),('pydeseq2-rna','examples/data/real/bulk-rna.json','real_subset'),('sklearn-knn','examples/data/real/annotation.json','real_processed_subset'),('sklearn-centroid','examples/data/real/annotation.json','real_processed_subset'),('biopack-region-counts','examples/data/signac/regions.json','upstream_fixture'),('biopack-atac-qc','examples/data/signac/qc.json','upstream_fixture'),('sklearn-svd','examples/fixtures/embedding.json','synthetic'),('sklearn-nmf','examples/fixtures/embedding.json','synthetic'),('biopack-pseudobulk','examples/fixtures/pseudobulk.json','synthetic'),('scipy-ora','examples/fixtures/ora.json','synthetic'),('biopack-tfidf','examples/fixtures/tfidf.json','synthetic'),('biopack-peak-union','examples/fixtures/union.json','synthetic'),('sklearn-kmeans','examples/fixtures/cluster.json','synthetic'),('scanpy-hvg','examples/fixtures/hvg.json','synthetic')]
    for tool,path,kind in cases:
        output=folder/tool; rp=ROOT/path
        record={'tool':tool,'runtime':args.runtime,'data_kind':kind,'request':path,'output':output.relative_to(ROOT).as_posix(),'status':'not_run'}
        if rp.exists():
            record['request_sha256']=sha256(rp); record['contract_id']=read_json(rp)['contract_id']
            try:
                result=run(tool,rp,output,args.runtime); record.update(status=result['status'],errors=result.get('errors',[]),image_id=result.get('image_id'))
            except Exception as exc: record.update(status='failed',errors=[{'code':getattr(exc,'code','E_EXECUTION'),'message':str(exc)}])
        else: record.update(status='blocked',reason='Input download/preparation did not succeed')
        evidence.append(record); write_json(folder/'evidence.json',evidence); print(tool,record['status'],flush=True)
    if args.runtime=='docker':
        tool='edger-rna'; path='examples/data/real/bulk-rna.json'; rp=ROOT/path; output=folder/tool
        rec={'tool':tool,'runtime':args.runtime,'data_kind':'real_subset','request':path,'request_sha256':sha256(rp),'contract_id':read_json(rp)['contract_id'],'output':output.relative_to(ROOT).as_posix()}
        try:
            result=run(tool,rp,output,args.runtime); rec.update(status=result['status'],errors=result.get('errors',[]),image_id=result.get('image_id'))
        except Exception as exc: rec.update(status='failed',errors=[{'code':getattr(exc,'code','E_EXECUTION'),'message':str(exc)}])
        evidence.append(rec); write_json(folder/'evidence.json',evidence); print(tool,rec['status'],flush=True)
    write_json(ROOT/f'artifacts/latest-{args.runtime}.json',{'evidence':(folder/'evidence.json').relative_to(ROOT).as_posix()})
if __name__=='__main__': main()

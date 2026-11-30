"""Prepare an explicit DEVELOPMENT pilot, never a held-out benchmark.

Two non-overlapping feature subsets of one public experiment are two input
checks, NOT two independent cohorts. Does not run a scientific algorithm.
"""
import argparse
import copy
import hashlib
import json
import sys
import tarfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.validation import validate_inputs


def prepare(output):
    output=Path(output).resolve(); require(not output.exists(),'E_OUTPUT_EXISTS','Use a fresh pilot directory')
    output.mkdir(parents=True)
    source=ROOT/'examples/data/real'; prior=read_json(source/'data-provenance.json')['bulk_rna']
    counts_path=source/'pasilla_gene_counts.tsv'; samples_path=source/'pasilla_sample_annotation.csv'
    require(sha256(counts_path)==prior['source_sha256'],'E_CHECKSUM','Original counts changed')
    require(sha256(samples_path)==prior['sample_annotation_sha256'],'E_CHECKSUM','Original annotation changed')
    counts=pd.read_csv(counts_path,sep='\t',index_col=0)
    samples=pd.read_csv(samples_path,index_col=0); samples.index=samples.index.str.replace('fb','',regex=False)
    samples=samples.loc[samples.type=='paired-end'].copy()
    counts=counts.loc[:,samples.index]; counts=counts.loc[(counts>=10).sum(axis=1)>=2]
    require(len(counts)>=600,'E_EMPTY','Insufficient features for two distinct subsets')
    template=read_json(source/'bulk-rna.json'); datasets=[]; checks=[]; selections=[]
    for number in range(2):
        name=f'pasilla_features_{number+1}'; folder=output/name; folder.mkdir()
        c=counts.iloc[number*300:(number+1)*300]
        obs=pd.DataFrame({'sample_id':samples.index,'donor_id':samples.index,'condition':samples.condition},index=samples.index)
        a=ad.AnnData(sparse.csr_matrix(c.T.to_numpy()),obs=obs,var=pd.DataFrame(index=c.index));a.layers['counts']=a.X.copy()
        req=copy.deepcopy(template); d=req['inputs']['matrix']
        a.uns['biopack']={k:d[k] for k in ('modality','scale','unit','observation_unit','species','feature_namespace','feature_version','normalization')}
        path=folder/'counts.h5ad';a.write_h5ad(path);d.update(path=path.name,sha256=sha256(path))
        req['execution'].update(memory_mb=4096,timeout_seconds=300)
        rp=folder/'request.json';write_json(rp,req);validate_inputs(req,folder)
        datasets.append({'id':name,'request':str(rp)})
        checks.append({'case':name,'expected':'accepted','observed':'accepted','status':'passed','request_sha256':sha256(rp)})
        selections.append({'id':name,'shape':list(a.shape),'feature_ids':list(a.var_names),'sample_ids':list(a.obs_names),'conditions':a.obs.condition.to_dict(),'sha256':sha256(path)})
        for case,expected in [('fractional_counts','E_SCALE'),('duplicate_replicate','E_ID'),('absent_contrast','E_CONTRAST')]:
            neg=folder/case;neg.mkdir(); bad=copy.deepcopy(req); b=a.copy()
            if case=='fractional_counts':
                b.layers['counts']=b.layers['counts'].astype(float);b.layers['counts'].data[0]+=0.5
            elif case=='duplicate_replicate': b.obs.loc[b.obs.index[1],'donor_id']=str(b.obs.donor_id.iloc[0])
            else: bad['parameters']['contrast']['numerator']='not_present'
            b.write_h5ad(neg/'counts.h5ad');bad['inputs']['matrix']['sha256']=sha256(neg/'counts.h5ad');write_json(neg/'request.json',bad)
            try:validate_inputs(bad,neg);observed='accepted'
            except Exception as exc:observed=getattr(exc,'code',type(exc).__name__)
            checks.append({'case':name+'/'+case,'expected':expected,'observed':observed,'status':'passed' if observed==expected else 'failed','request_sha256':sha256(neg/'request.json')})
    archive=ROOT/'artifacts/core-sif-02/image.docker.tar'
    receipt=read_json(ROOT/'artifacts/core-sif-02/receipt.json')
    require(sha256(archive)==receipt['docker_archive']['sha256'],'E_CHECKSUM','OCI archive differs from conversion receipt')
    with tarfile.open(archive) as stream:
        entries=json.load(stream.extractfile('manifest.json'))
        require(len(entries)==1,'E_IMAGE','Expected exactly one archived image')
        image_id='sha256:'+hashlib.sha256(stream.extractfile(entries[0]['Config']).read()).hexdigest()
    manifest={'arena_id':'bulk_rna_development_pilot','stage':'development_pilot',
              'contract_id':template['contract_id'],'methods':[{'id':'pydeseq2','tool':'pydeseq2-rna'},{'id':'edger','tool':'edger-rna'}],
              'datasets':datasets,'runtimes':[
                  {'id':'docker','backend':'docker','image':image_id},
                  {'id':'singularity','backend':'singularity','image':str(ROOT/'artifacts/core-sif-02/image.sif'),
                   'oci_archive':str(archive),'conversion_receipt':str(ROOT/'artifacts/core-sif-02/receipt.json')}],
              'metric':{'entrypoint':'biopack.arena_metrics:differential_summary','parameters':{'alpha':0.05}}}
    write_json(output/'arena.json',manifest)
    write_json(output/'input-checks.json',checks)
    write_json(output/'data-receipt.json',{'stage':'development_pilot','source':prior['source'],
        'source_files':{str(counts_path):sha256(counts_path),str(samples_path):sha256(samples_path)},
        'selection':'paired-end cultures only; >=10 counts in >=2 samples; first and next 300 genes in source order; no DE labels used',
        'subsets':selections,'independent_studies':1,'ground_truth':None,
        'limitations':['Same four experimental cultures, not independent datasets or human donors',
                       'Count-unit annotation inherited from existing curated fixture; full profile lifecycle remains draft',
                       'No biological accuracy or full-scale performance claim'],
        'negative_checks':len(checks)-2,'legal_checks':2,'model_calls':0,
        'manual_interventions':['Developer authored pilot preparation, arena runner and task reader; not automatic onboarding']})
    return {'status':'passed' if all(x['status']=='passed' for x in checks) else 'failed','checks':len(checks),'manifest':str(output/'arena.json')}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);args=p.parse_args();print(prepare(args.output))

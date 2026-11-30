"""Add one real-data input to the development arena without changing adapters.

This is another non-overlapping gene subset of the SAME pasilla study, not a
new independent cohort. Existing requests are reused unchanged, not rewritten.
"""
import argparse
import copy
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import anndata as ad
import pandas as pd
from scipy import sparse
from biopack.arena import freeze, verify
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.validation import validate_inputs


def prepare(base_lock, output):
    base=read_json(base_lock);verify(base);output=Path(output).resolve()
    require(not output.exists(),'E_OUTPUT_EXISTS','Use a fresh increment directory')
    source=ROOT/'examples/data/real';origin=read_json(source/'data-provenance.json')['bulk_rna']
    counts_path=source/'pasilla_gene_counts.tsv';sample_path=source/'pasilla_sample_annotation.csv'
    require(sha256(counts_path)==origin['source_sha256'] and sha256(sample_path)==origin['sample_annotation_sha256'],
            'E_CHECKSUM','Source data changed')
    samples=pd.read_csv(sample_path,index_col=0);samples.index=samples.index.str.replace('fb','',regex=False)
    samples=samples.loc[samples.type=='paired-end']
    counts=pd.read_csv(counts_path,sep='\t',index_col=0).loc[:,samples.index]
    counts=counts.loc[(counts>=10).sum(axis=1)>=2].iloc[600:900]
    require(len(counts)==300,'E_EMPTY','Need 300 additional features')
    for d in base['datasets']:
        req=read_json(d['request']);a=ad.read_h5ad(Path(d['request']).parent/req['inputs']['matrix']['path'])
        require(set(a.var_names).isdisjoint(counts.index),'E_ID','Increment overlaps existing feature sets')
    req=copy.deepcopy(read_json(base['datasets'][0]['request']));desc=req['inputs']['matrix']
    obs=pd.DataFrame({'sample_id':samples.index,'donor_id':samples.index,'condition':samples.condition},index=samples.index)
    a=ad.AnnData(sparse.csr_matrix(counts.T.to_numpy()),obs=obs,var=pd.DataFrame(index=counts.index))
    a.layers['counts']=a.X.copy()
    a.uns['biopack']={k:desc[k] for k in ('modality','scale','unit','observation_unit','species','feature_namespace','feature_version','normalization')}
    output.mkdir(parents=True);a.write_h5ad(output/'counts.h5ad')
    desc.update(path='counts.h5ad',sha256=sha256(output/'counts.h5ad'))
    write_json(output/'request.json',req);validate_inputs(req,output)
    manifest={'arena_id':'bulk_rna_incremental_input','stage':'development_pilot','contract_id':base['contract_id'],
              'methods':[{k:m[k] for k in ('id','tool')} for m in base['methods']],
              'datasets':[{'id':'pasilla_features_3','request':str(output/'request.json')}],
              'runtimes':[{k:r[k] for k in ('id','backend','image')} for r in base['runtimes']], 'metric':base['metric']}
    write_json(output/'arena.json',manifest)
    write_json(output/'increment-receipt.json',{'stage':'development_pilot','independent_studies':1,
        'base_lock_sha256':sha256(base_lock),'preparation_script_sha256':sha256(__file__),
        'selection':'Same paired-end cultures and count filter; source feature positions 600:900, zero overlap with first two inputs',
        'source_files':{str(counts_path):sha256(counts_path),str(sample_path):sha256(sample_path)},
        'sample_ids':list(a.obs_names),'feature_ids':list(a.var_names),'input_sha256':sha256(output/'counts.h5ad'),
        'prior_request_hashes_unchanged':{d['id']:sha256(d['request']) for d in base['datasets']},
        'adapter_or_dispatcher_changes':False,'automatic_onboarding':False,'model_calls':0})
    return freeze(output/'arena.json',output/'arena.lock.json')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--base-lock',required=True);p.add_argument('--output',required=True)
    a=p.parse_args();print(prepare(a.base_lock,a.output))

"""Prepare public paired RNA inputs; no statistical fit or labels used in selection."""
import argparse
import copy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.validation import validate_inputs


def prepare(study, output):
    study=Path(study).resolve();output=Path(output).resolve()
    require(not output.exists(),'E_OUTPUT_EXISTS','Use a fresh preparation directory')
    downloads=read_json(study/'downloads.json')
    # The download manifest is preserved independently from this transformation.
    export=read_json(study/'export/receipt.json')
    require(export['status']=='passed','E_SOURCE','Original assay export failed')
    require(sha256(study/'sources/airway.RData')==export['data_sha256'],'E_CHECKSUM','Changed source assay')
    counts=pd.read_csv(study/'export/counts.tsv',sep='\t',index_col=0)
    samples=pd.read_csv(study/'export/samples.tsv',sep='\t',index_col=0)
    official=pd.read_csv(study/'sources/sample_table.csv',index_col=0)
    official=official.set_index('Run',drop=False)
    sra=pd.read_csv(study/'sources/SraRunInfo_SRP033351.csv',index_col='Run')
    require(list(counts.columns)==list(samples.index),'E_ID','Export axes differ')
    for col in ['cell','dex','BioSample','SampleName','Run']:
        require(samples[col].astype(str).equals(official.loc[samples.index,col].astype(str)), 'E_SOURCE','Sample table disagrees with serialized assay: '+col)
    require(sra.loc[samples.index,'LibraryLayout'].eq('PAIRED').all(),'E_SOURCE','Expected paired-end RNA libraries')
    require(sra.loc[samples.index,'ScientificName'].eq('Homo sapiens').all(),'E_SOURCE','Unexpected organism')
    require(samples.albut.eq('untrt').all(),'E_DESIGN','Unexpected additional treatment')
    require(samples.cell.nunique()==4 and len(samples)==8,'E_DESIGN','Expected four original pairs')
    counts=counts.loc[(counts>=10).sum(axis=1)>=3]
    require(len(counts)>=1000,'E_EMPTY','Insufficient genes')
    output.mkdir(parents=True)
    datasets=[];checks=[];subsets=[]
    template=read_json(ROOT/'examples/data/real/bulk-rna.json')
    for number in range(2):
        name=f'airway_features_{number+1}';folder=output/name;folder.mkdir()
        c=counts.iloc[number*500:(number+1)*500]
        obs=samples.copy();obs['sample_id']=obs.index;obs['donor_id']=obs.cell
        obs['source_subject_id']=obs.cell;obs['condition']=obs.dex
        a=ad.AnnData(sparse.csr_matrix(c.T.to_numpy(dtype=np.int64)),obs=obs,var=pd.DataFrame(index=c.index))
        a.layers['counts']=a.X.copy()
        req=copy.deepcopy(template);req['contract_id']='differential_expression/bulk_paired_counts@1.0.0'
        req['parameters']={'contrast':{'column':'condition','numerator':'trt','denominator':'untrt'},'alpha':0.05}
        req['execution'].update(cpus=1,memory_mb=4096,timeout_seconds=300,seed=17)
        d=req['inputs']['matrix'];d.update(species='Homo sapiens',feature_namespace='Ensembl',feature_version='GRCh37.Ensembl75',normalization='none',layer='counts',path='counts.h5ad')
        a.uns['biopack']={k:d[k] for k in ('modality','scale','unit','observation_unit','species','feature_namespace','feature_version','normalization')}
        a.uns['source']={'accession':'GSE52778','airway_version':'1.26.0','source_commit':'c823b73eae3bd60497d5054924a417097406932a','pairing_status':'consistent_with_published_metadata_not_independently_biologically_verified','selection':'source order after label-blind count filter'}
        a.write_h5ad(folder/'counts.h5ad');d['sha256']=sha256(folder/'counts.h5ad');write_json(folder/'request.json',req)
        validate_inputs(req,folder)
        datasets.append({'id':name,'request':str(folder/'request.json')})
        checks.append({'case':name,'expected':'accepted','observed':'accepted','status':'passed'})
        subsets.append({'id':name,'shape':list(a.shape),'samples':a.obs.to_dict(orient='index'),'feature_ids':list(a.var_names),'input_sha256':d['sha256'],'request_sha256':sha256(folder/'request.json')})
        # One realistic invalid variation per check; synthetic mutations are not scientific data.
        for case,expected in [('incomplete_pair','E_PAIRING'),('duplicate_condition','E_PAIRING'),('source_conflict','E_PAIRING'),('independent_profile','E_ID'),('read_unit','E_SCHEMA'),('fractional_counts','E_SCALE'),('unmodelled_batch','E_DESIGN'),('too_few_pairs','E_REPLICATES')]:
            bad=copy.deepcopy(req);b=a.copy();neg=folder/case;neg.mkdir()
            if case=='incomplete_pair':b=b[1:].copy()
            elif case=='duplicate_condition':b.obs.loc[b.obs.index[1],'condition']='untrt'
            elif case=='source_conflict':b.obs['source_subject_id']=b.obs.source_subject_id.astype(str);b.obs.loc[b.obs.index[1],'source_subject_id']='conflicting_source'
            elif case=='independent_profile':bad['contract_id']='differential_expression/bulk_counts@1.0.0'
            elif case=='read_unit':bad['inputs']['matrix']['unit']='read';b.uns['biopack']['unit']='read'
            elif case=='fractional_counts':b.layers['counts']=b.layers['counts'].astype(float);b.layers['counts'].data[0]+=0.5
            elif case=='unmodelled_batch':b.obs['batch']=['batch_1','batch_2']*4
            else:b=b[:4].copy()
            b.write_h5ad(neg/'counts.h5ad');bad['inputs']['matrix']['sha256']=sha256(neg/'counts.h5ad');write_json(neg/'request.json',bad)
            try:validate_inputs(bad,neg);observed='accepted'
            except Exception as exc:observed=getattr(exc,'code',type(exc).__name__)
            checks.append({'case':name+'/'+case,'expected':expected,'observed':observed,'status':'passed' if observed==expected else 'failed'})
    write_json(output/'datasets.json',datasets);write_json(output/'input-checks.json',checks)
    write_json(output/'data-receipt.json',{'stage':'development_pilot','accession':'GSE52778','source_manifest_sha256':sha256(study/'downloads.json'),'export_receipt_sha256':sha256(study/'export/receipt.json'),'selection':'>=10 fragment counts in >=3 of 8 samples; first/next 500 genes in original order; no condition or evaluation labels used','source_files':{str(p):sha256(p) for p in (study/'sources').iterdir() if p.is_file()},'export_files':{str(p):sha256(p) for p in (study/'export').glob('*.tsv')},'subsets':subsets,'independent_studies':1,'donors':4,'model_calls':0,'ground_truth':None,'limitation':'Two feature subsets of one study; not independent cohorts; no full-transcriptome or accuracy claim','manual_interventions':['Developer selected and prepared dataset, defined paired profile and wrote fixed adapters/references; not automatic onboarding']})
    return {'status':'passed' if all(x['status']=='passed' for x in checks) else 'failed','checks':len(checks),'datasets':datasets}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--study',required=True);p.add_argument('--output',required=True)
    a=p.parse_args();print(prepare(a.study,a.output))

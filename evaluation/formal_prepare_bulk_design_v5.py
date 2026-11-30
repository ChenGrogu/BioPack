"""Prepare published whole cohorts/defined cell compartment, inside a container.

No random sample or top-gene truncation. The minimum-count filter is fixed before
method fitting and does not use differential-expression results.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse


def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')


def geo_metadata(path):
    records={};current=None
    with gzip.open(path,'rt',errors='strict') as f:
        for line in f:
            if line.startswith('^SAMPLE = '):
                current=line.strip().split(' = ',1)[1];records[current]={}
            elif current and line.startswith('!Sample_') and ' = ' in line:
                k,v=line.rstrip('\n').split(' = ',1)
                records[current].setdefault(k,[]).append(v)
    return records


def main(root,dest):
    dest.mkdir(exist_ok=False);mirror=root/'bottomly-downloads-04';download=root/'downloads-01'
    receipts=[];datasets=[]
    for name in ('bottomly_21_mice','mammary_luminal_6'):
        out=dest/name;out.mkdir()
        if name=='bottomly_21_mice':
            source=mirror/'bottomly_count_table.txt';meta=mirror/'bottomly_phenodata.txt'
            counts=pd.read_csv(source,sep='\t',index_col=0)
            design=pd.read_csv(meta,sep=r'\s+',index_col=0,dtype=str)
            assert counts.columns.tolist()==design.index.tolist() and design['num.tech.reps'].eq('1').all()
            ena_path=root/'bottomly-downloads-05/Bottomly-ENA-run-design.tsv'
            ena=pd.read_csv(ena_path,sep='\t',dtype=str).set_index('experiment_accession')
            assert ena.index.is_unique and set(counts.columns)==set(ena.index)
            ena=ena.loc[counts.columns]
            assert ena.sample_accession.is_unique and ena.library_layout.eq('SINGLE').all()
            assert all((alias.startswith('B6_') and strain=='C57BL/6J') or (alias.startswith('D2_') and strain=='DBA/2J') for alias,strain in zip(ena.sample_alias,design.strain))
            assert all(alias.rsplit('_',1)[1]==batch for alias,batch in zip(ena.sample_alias,design['experiment.number']))
            evidence=ena.to_dict(orient='index')
            obs=pd.DataFrame({'sample_id':design.index,'donor_id':ena.sample_accession,
                'source_subject_id':ena.sample_accession, 'condition':design.strain,
                'batch':design['experiment.number']},index=design.index)
            covs=['batch'];numerator='DBA/2J';denominator='C57BL/6J';unit='read';namespace='Ensembl';version='ReCount_2011_published_gene_identifiers'
            note='All 21 independently sampled mice; biological independence stated by study. Subject keys are unique ENA BioSample accessions; accession, strain, flowcell and single-end layout are cross-checked. They are not independently genotyped donor identities. Three flowcell experiments explicitly adjusted. Secondary published distribution retained because primary host TLS expired.'
            sources=[source,meta,ena_path,root/'bottomly-downloads-01/GSE26024-geo.soft.gz']
        else:
            source=download/'GSE60450-counts.txt.gz';meta=mirror/'GSE60450-targets.txt'
            raw=pd.read_csv(source,sep='\t',index_col=0);targets=pd.read_csv(meta,sep='\t',index_col=0,dtype=str)
            countcols=[c for c in raw if c!='Length']
            correspondence={c:'MCL1.'+re.search(r'MCL1[-.]([A-Z]{2})',c).group(1) for c in countcols}
            assert set(correspondence.values())==set(targets.index) and len(correspondence)==12
            selected=[c for c in countcols if targets.loc[correspondence[c],'CellType']=='L']
            counts=raw[selected].copy();counts.columns=[targets.loc[correspondence[c],'GEO'] for c in selected]
            t=targets.loc[[correspondence[c] for c in selected]].copy();t.index=counts.columns
            assert t.Status.value_counts().to_dict()=={'virgin':2,'pregnant':2,'lactating':2}
            geo_path=download/'GSE60450-geo.soft.gz';geo=geo_metadata(geo_path)
            ena_path=root/'mammary-downloads-01/GSE60450-ENA-run-design.tsv'
            ena=pd.read_csv(ena_path,sep='\t',dtype=str).set_index('run_accession')
            assert ena.index.is_unique
            evidence={}
            for sid,row in t.iterrows():
                assert sid in geo
                er=ena.loc[row.SRA]
                assert er.library_layout=='SINGLE'
                assert any(er.experiment_accession in text for text in geo[sid]['!Sample_relation'])
                assert any(er.sample_accession in text for text in geo[sid]['!Sample_relation'])
                assert any('luminal' in text.lower() for text in geo[sid]['!Sample_source_name_ch1'])
                assert any('developmental stage: '+{'virgin':'virgin','pregnant':'18.5 day pregnancy','lactating':'2 day lactation'}[row.Status]==text for text in geo[sid]['!Sample_characteristics_ch1'])
                evidence[sid]={'SRA':row.SRA,'ENA':er.to_dict(),'source_column':[k for k,v in correspondence.items() if targets.loc[v,'GEO']==sid][0],'title':geo[sid].get('!Sample_title'),'characteristics':geo[sid].get('!Sample_characteristics_ch1')}
            obs=pd.DataFrame({'sample_id':counts.columns,'donor_id':[ena.loc[t.loc[s,'SRA'],'sample_accession'] for s in counts.columns],
                'source_subject_id':[ena.loc[t.loc[s,'SRA'],'sample_accession'] for s in counts.columns],'condition':t.Status},index=counts.columns)
            covs=[];numerator='lactating';denominator='virgin';unit='read';namespace='Entrez';version='GRCm38_NCBI38.1_author_count_table'
            note='All six luminal biological samples across virgin/pregnant/lactating states. Basal compartment excluded by a priori biological definition, not by DE outcome. All luminal libraries are in the same published lane. Read counts follow GEO processing and independently checked ENA SINGLE layout. Older WEHI web text says paired-end fragments, conflicting with primary run metadata; conflict preserved, not used to relabel this GEO table. Two biological replicates per state limits inference.'
            sources=[source,meta,geo_path,ena_path,mirror/'GSE60450-methods.html']
        counts.index=counts.index.astype(str)
        values=counts.to_numpy();assert np.isfinite(values).all() and (values>=0).all() and (values==np.floor(values)).all()
        assert counts.index.is_unique and counts.columns.is_unique
        before=counts.shape
        keep=(counts>=10).sum(axis=1)>=2
        counts=counts.loc[keep];assert len(counts)>5000
        matrix=sparse.csr_matrix(counts.to_numpy().T,dtype=np.int64)
        a=ad.AnnData(X=None,obs=obs.astype(str),var=pd.DataFrame(index=counts.index))
        a.layers['counts']=matrix
        semantics=dict(modality='rna',scale='raw_counts',unit=unit,observation_unit='biological_sample',species='Mus musculus',feature_namespace=namespace,feature_version=version,normalization='none')
        a.uns['biopack']=semantics;a.write_h5ad(out/'counts.h5ad',compression='gzip')
        req=dict(protocol_version='1.0.0',contract_id='differential_expression/bulk_design_counts@1.0.0',
            inputs={'matrix':dict(semantics,path='counts.h5ad',sha256=sha(out/'counts.h5ad'),format='h5ad',semantic_type='bulk_rna_observed_counts',axis='observations_by_features',layer='counts')},
            parameters={'contrast':{'column':'condition','numerator':numerator,'denominator':denominator},'alpha':0.05,'categorical_covariates':covs},
            execution=dict(seed=17,cpus=4,memory_mb=12288,timeout_seconds=1800,network=False))
        save(out/'request.json',req);save(out/'identity-evidence.json',evidence)
        receipt=dict(dataset=name,data_kind='published_real_data',before_features_samples=list(before),retained_observations_features=list(a.shape),
            preprocessing='Retain all genes with >=10 observed counts in >=2 samples; no random cell/sample/gene truncation; no normalization before method.',
            biological_scope=note,sources={str(p):sha(p) for p in sources},request_sha256=sha(out/'request.json'),matrix_sha256=sha(out/'counts.h5ad'),script_sha256=sha(__file__))
        save(out/'preparation.json',receipt);receipts.append(receipt)
        datasets.append(dict(id=name,request=str(out/'request.json')))
    save(dest/'preparation.json',{'datasets':receipts});save(dest/'datasets.json',datasets)
    print(json.dumps([{'dataset':r['dataset'],'shape':r['retained_observations_features']} for r in receipts]))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();main(a.root,a.output)

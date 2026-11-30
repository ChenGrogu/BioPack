"""Prepare donor-separated annotation inputs and evaluator-only published labels.

All transformations are declared data preparation. No classifier is fitted on
the controller. Query labels never affect QC, cell selection or gene selection.
"""
import argparse
import copy
import gzip
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.validation import validate_inputs
from biopack.annotation_evaluation import check_split


def prepare(study,output):
    study=Path(study).resolve();output=Path(output).resolve()
    require(not output.exists(),'E_OUTPUT_EXISTS','Use a new preparation directory')
    source=study/'downloads-02';manifest=read_json(source/'downloads.json')
    for item in manifest['files']:
        require(item['status']=='passed' and sha256(item['path'])==item['sha256'],'E_CHECKSUM','Changed/failed source download')
    receipt=read_json(study/'metadata/receipt.json')
    require(receipt['source_sha256']==sha256(source/'muraro-coldata.rds') and receipt['output_sha256']==sha256(study/'metadata/cell-metadata.tsv'),'E_CHECKSUM','Metadata decode differs from pinned source')
    metadata=pd.read_csv(study/'metadata/cell-metadata.tsv',sep='\t',index_col=0,dtype=str,keep_default_na=False)
    chunks=[];genes=[];cells=None
    for frame in pd.read_csv(source/'muraro-counts.tsv.gz',sep='\t',index_col=0,chunksize=128):
        if cells is None:cells=list(frame.columns)
        require(cells==list(frame.columns),'E_ID','Inconsistent source columns')
        values=frame.to_numpy(dtype=np.float64)
        require(np.isfinite(values).all() and (values>=0).all(),'E_SCALE','Invalid published transcript estimates')
        # Muraro applies a 256-UMI Poisson occupancy correction. Preserve the
        # original real values; never round or register these as raw counts.
        chunks.append(sparse.csr_matrix(values));genes.extend(frame.index)
    require(cells==list(metadata.index) and len(set(genes))==len(genes),'E_ASSET_IDENTITY','Count and annotation IDs/order disagree')
    x=sparse.vstack(chunks,format='csr').T.tocsr();genes=np.array(genes)
    require(x.shape==(3072,19140),'E_ASSET_IDENTITY','Unexpected pinned dataset shape')
    require(set(metadata.donor)=={'D28','D29','D30','D31'},'E_ASSET_IDENTITY','Unexpected donors')
    geo=gzip.open(source/'geo-family.soft.gz','rt').read()
    for donor in metadata.donor.unique():
        require('Donor '+donor+', live sorted cells' in geo,'E_ASSET_IDENTITY','Donor not present in GEO sample titles')
    for cell,row in metadata.iterrows():
        match=re.fullmatch(r'(D\d+)-(\d+)_(\d+)',cell)
        require(match is not None and match[1]==row.donor and match[2]==row.plate,'E_ASSET_IDENTITY','Source cell/donor/plate conflict')
    endogenous=~np.char.startswith(genes.astype(str),'ERCC-');x=x[:,endogenous].tocsr();genes=genes[endogenous]
    totals=np.asarray(x.sum(axis=1)).ravel();detected=np.asarray((x>0).sum(axis=1)).ravel()
    eligible=(totals>=1000)&(detected>=200)
    selected={}
    for donor in ['D28','D29','D30','D31']:
        mask=eligible & metadata.donor.eq(donor).to_numpy()
        if donor in ('D28','D29'):mask &= metadata.label.ne('').to_numpy()
        indices=np.flatnonzero(mask)[:120]
        require(len(indices)==120,'E_EMPTY','Insufficient cells for predeclared donor split')
        selected[donor]=indices
    reference_indices=np.concatenate([selected['D28'],selected['D29']])
    normalized=sparse.diags(np.divide(10000.,totals,out=np.zeros_like(totals,dtype=float),where=totals>0))@x
    normalized=normalized.tocsr();normalized.data=np.log1p(normalized.data)
    train=normalized[reference_indices];mean=np.asarray(train.mean(axis=0)).ravel()
    variance=np.asarray(train.power(2).mean(axis=0)).ravel()-mean**2
    feature_order=np.argsort(-variance,kind='stable')[:2000]
    require((variance[feature_order]>0).all(),'E_EMPTY','Insufficient variable reference genes')
    selected_genes=genes[feature_order]
    descriptor={'format':'h5ad','semantic_type':'rna_log_matrix','axis':'observations_by_features','layer':'X',
        'modality':'rna','scale':'log1p_normalized','unit':'log_expression','observation_unit':'cell',
        'species':'Homo sapiens','feature_namespace':'GSE85241_symbol_chromosome','feature_version':'GSE85241-hg19-original-feature-IDs',
        'normalization':'endogenous_estimated_transcript_total_10000_then_natural_log1p'}
    def make(indices,is_reference=False):
        original=metadata.iloc[indices];ids=original.index
        obs=pd.DataFrame({'sample_id':[i.split('_')[0] for i in ids],'donor_id':original.donor.to_numpy(),'source_cell_id':ids},index=ids)
        if is_reference:obs['label']=original.label.to_numpy()
        a=ad.AnnData(normalized[indices][:,feature_order].copy(),obs=obs,
            var=pd.DataFrame({'gene_symbol':[g.split('__')[0] for g in selected_genes]},index=selected_genes))
        a.uns['biopack']={k:descriptor[k] for k in ('modality','scale','unit','observation_unit','species','feature_namespace','feature_version','normalization')}
        return a
    output.mkdir(parents=True);(output/'evaluator').mkdir();(output/'method-inputs').mkdir()
    reference=make(reference_indices,True);datasets=[];checks=[];assets={};truth_index={}
    for donor in ('D30','D31'):
        folder=output/'method-inputs'/donor;folder.mkdir();query=make(selected[donor])
        truth=pd.DataFrame({'object_id':query.obs_names,'donor_id':query.obs.donor_id.to_numpy(),'label':metadata.loc[query.obs_names,'label'].to_numpy()})
        truth['label_status']=np.where(truth.label.ne(''),'available','unavailable')
        check_split(query,reference,truth)
        request=read_json(ROOT/'examples/fixtures/annotation.json')
        for role,a in [('query',query),('reference',reference)]:
            path=folder/(role+'.h5ad');a.write_h5ad(path,compression='gzip')
            request['inputs'][role]={**descriptor,'path':path.name,'sha256':sha256(path)}
        request['execution'].update(cpus=1,memory_mb=2048,timeout_seconds=180,seed=17)
        write_json(folder/'request.json',request);validate_inputs(request,folder)
        truth_path=output/'evaluator'/(donor+'.tsv');truth.to_csv(truth_path,sep='\t',index=False)
        key='truth_'+donor;assets[key]={'path':str(truth_path),'sha256':sha256(truth_path)}
        truth_index[request['inputs']['query']['sha256']]={'asset':key}
        datasets.append({'id':donor,'request':str(folder/'request.json')})
        checks.append({'case':donor,'status':'passed','query_shape':list(query.shape),'reference_shape':list(reference.shape),'labeled_queries':int(truth.label.ne('').sum())})
    index_path=output/'evaluator/index.json';write_json(index_path,truth_index)
    assets['truth_index']={'path':str(index_path),'sha256':sha256(index_path)}
    write_json(output/'datasets.json',datasets);write_json(output/'metric-assets.json',assets);write_json(output/'input-checks.json',checks)
    write_json(output/'data-receipt.json',{'study':'Muraro et al. 2016 / GSE85241','source_shape':[3072,19140],'source_manifest_sha256':sha256(source/'downloads.json'),
        'metadata_receipt_sha256':sha256(study/'metadata/receipt.json'),'source_identity':'GEO sample titles and count/metadata cell IDs plus donor/plate encoding cross-checked; biological identity not independently proven',
        'source_measurement_scale':'Poisson-corrected transcript estimates from 256 possible UMIs; real values preserved without rounding; not raw integer counts',
        'source_scale_evidence':'Muraro full-text RNA Sequencing Data Processing section; local muraro-fulltext.xml and receipt',
        'qc':'Endogenous transcript estimates >=1000 and >=200 detected endogenous genes; ERCC removed',
        'cell_selection':'First 120 eligible cells in original source order per donor. Reference D28/D29 additionally requires supplied labels; query D30/D31 selection never consults labels.',
        'reference_donors':['D28','D29'],'query_donors':['D30','D31'],'selected_cells':{k:list(metadata.index[v]) for k,v in selected.items()},
        'feature_selection':'Top 2000 log-normalized variance genes using reference D28/D29 only; source order breaks ties; not a claim of any Scanpy HVG flavor',
        'feature_ids':list(selected_genes),'normalization':descriptor['normalization'],'all_gene_library_size_before_feature_selection':True,
        'truth_isolation':'Evaluator TSVs outside method-inputs; no query labels, raw counts, embeddings or other metadata in query files',
        'label_provenance':'Published author-provided annotations curated by scRNAseq/ExperimentHub EH2693; source annotation agreement, not independently measured biological truth',
        'independent_studies':1,'query_donor_count':2,'reference_cells':240,'query_cells':240,'model_calls':0,'analysis_status':'not_run'})
    return {'status':'passed','datasets':datasets,'checks':checks}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--study',required=True);p.add_argument('--output',required=True);a=p.parse_args();print(prepare(a.study,a.output))

"""Prepare complete published MOp reference/Visium/Slide-seq inputs in a container."""
import argparse
import hashlib
import json
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse


def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        while b:=f.read(1048576):h.update(b)
    return h.hexdigest()


def save(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')


def clean(source, reference):
    a=ad.read_h5ad(source);x=sparse.csr_matrix(a.X)
    assert np.isfinite(x.data).all() and (x.data>=0).all() and np.equal(x.data,np.floor(x.data)).all(), 'Expected raw measured integer molecules'
    assert a.obs_names.is_unique
    before=a.shape
    keep_cells=np.asarray(x.sum(axis=1)).ravel()>0
    keep_genes=~a.var_names.duplicated(keep=False)&(np.asarray(x[keep_cells].sum(axis=0)).ravel()>0)
    obs=pd.DataFrame(index=a.obs_names[keep_cells]);obs['sample_id']=a.obs.loc[obs.index,'individual'].astype(str) if reference else source.stem
    if reference:
        obs['label']=a.obs.loc[obs.index,'subclass_label'].astype(str)
        assert obs.label.str.strip().ne('').all()
    else:
        for c in ('x','y'):obs[c]=pd.to_numeric(a.obs.loc[obs.index,c])
    b=ad.AnnData(X=None,obs=obs,var=pd.DataFrame(index=a.var_names[keep_genes]));b.layers['counts']=x[keep_cells][:,keep_genes]
    meta=dict(modality='rna',scale='raw_counts',unit='molecule',observation_unit='cell' if reference else 'spatial_location',species='Mus musculus',feature_namespace='gene_symbol',feature_version='Tangram_MOp_author_data_symbols',normalization='none')
    if not reference:meta.update(coordinate_units='image_pixel' if source.name.startswith('Allen-Visium') else 'source_coordinate_unit',coordinate_frame='original_author_x_y')
    b.uns['biopack']=meta
    return b,dict(path=str(source),sha256=sha(source),before=list(before),after=list(b.shape),filter='All nonzero cells/locations and nonzero uniquely identified genes. No random cells or top-feature subsampling; remove every duplicate gene ID rather than sum ambiguities.',removed_non_input_annotations='Other obs fields, obsm predicted proportions, images and logcounts excluded.')


def main(root,out):
    out.mkdir(exist_ok=False)
    reference,rr=clean(root/'spatial-inspection-01/mop_sn_tutorial.h5ad',True)
    reference.write_h5ad(out/'reference.h5ad',compression='gzip')
    markers_path=root/'spatial-downloads-01/MOp_markers.csv'
    markers=pd.read_csv(markers_path,index_col=0).iloc[:,0].astype(str)
    assert markers.is_unique
    rows=[]
    for name,source in [('visium_mop',root/'spatial-downloads-01/Allen-Visium_Allen1_cell_count.h5ad'),('slideseq_mop',root/'spatial-inspection-01/slideseq_MOp_1217.h5ad')]:
        d=out/name;d.mkdir();target,tr=clean(source,False);target.write_h5ad(d/'spatial.h5ad',compression='gzip')
        genes=sorted(set(markers)&set(reference.var_names)&set(target.var_names));assert len(genes)>0
        pd.DataFrame({'feature_id':genes}).to_csv(d/'training_genes.tsv',sep='\t',index=False)
        refdesc=dict(reference.uns['biopack'],path='../reference.h5ad',sha256=sha(out/'reference.h5ad'),format='h5ad',semantic_type='rna_count_matrix',axis='observations_by_features',layer='counts')
        spdesc=dict(target.uns['biopack'],path='spatial.h5ad',sha256=sha(d/'spatial.h5ad'),format='h5ad',semantic_type='spatial_rna_counts',axis='observations_by_features',layer='counts')
        features=dict(path='training_genes.tsv',sha256=sha(d/'training_genes.tsv'),format='tsv',semantic_type='training_gene_set',species='Mus musculus',feature_namespace='gene_symbol',source='https://storage.googleapis.com/tommaso-brain-data/tangram_demo/MOp_markers.csv',version=sha(markers_path),selection_scope='external_reference_not_evaluation_targets')
        req=dict(protocol_version='1.0.0',contract_id='spatial_mapping/reference_populations@1.0.0',inputs=dict(reference=refdesc,spatial=spdesc,training_features=features),parameters=dict(max_epochs=1000,learning_rate=0.1,density_prior='rna_count_based'),execution=dict(seed=17,cpus=4,memory_mb=12288,timeout_seconds=3600,network=False))
        save(d/'request.json',req)
        receipt=dict(dataset=name,reference=rr,spatial=tr,reference_populations=reference.obs.label.nunique(),source_markers=len(markers),used_markers=len(genes),training_feature_selection='Published MOp markers intersect observed, nonzero, case-sensitive common genes; no target biological labels used.',reference_cohort='All 26431 nuclei from author tutorial, not a claim of reproducing the batch-9 subset in a downstream benchmark.',spatial_coordinates='Author x/y values; Visium image pixels, Slide-seq units not independently established; not assumed micrometers.',metrics='Technical fidelity and output semantics only; no independent spatial ground truth.',script_sha256=sha(__file__))
        save(d/'preparation.json',receipt);rows.append(receipt);print(name,reference.shape,target.shape,len(genes),flush=True)
    save(out/'preparation.json',{'datasets':rows})


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--study',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();main(a.study,a.output)

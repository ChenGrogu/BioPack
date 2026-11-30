"""Container-only full-dataset preparation for capacity/fidelity calibration.

No random cells, arbitrary gene prefixes or outcome-based feature selection.
Output receipts distinguish development calibration from heldout experiments.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

import anndata as ad
import h5py
import numpy as np
import pandas as pd
from scipy import sparse


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        while block := f.read(1024 * 1024): h.update(block)
    return h.hexdigest()


def write(path, data):
    Path(path).write_text(json.dumps(data, indent=2), encoding='utf-8')


def execution():
    return dict(seed=17, timeout_seconds=1800, cpus=4, memory_mb=12288, network=False)


def atac(source, output):
    species = {'atac_pbmc_500_nextgem': 'Homo sapiens', 'atac_v1_adult_brain_fresh_5k': 'Mus musculus'}
    for name, sp in species.items():
        path = source / (name+'-1.1.0.h5')
        with h5py.File(path) as f:
            g=f['matrix']; assert str(f.attrs['software_version'])=='1.1.0'
            x=sparse.csc_matrix((g['data'][:],g['indices'][:],g['indptr'][:]),shape=tuple(g['shape'][:])).T.tocsr()
            barcodes=np.array([v.decode() for v in g['barcodes'][:]])
            features=np.array([v.decode() for v in g['features/id'][:]])
            assemblies={v.decode() for v in g['features/genome'][:]}; assert len(assemblies)==1
            assembly=assemblies.pop(); assert {v.decode() for v in g['features/feature_type'][:]}=={'Peaks'}
        source_shape=list(x.shape)
        cells=np.asarray(x.sum(axis=1)).ravel()>0
        regions=np.asarray(x[cells].sum(axis=0)).ravel()>0
        x=x[cells][:,regions].tocsr(); x.sort_indices()
        coords=[re.fullmatch(r'([^:]+):(\d+)-(\d+)',v).groups() for v in features[regions]]
        var=pd.DataFrame({'chrom':[v[0] for v in coords], 'start':[int(v[1]) for v in coords], 'end':[int(v[2]) for v in coords]},index=[assembly+':'+v for v in features[regions]])
        var['region_id']=var.index
        rows=[[str(i),str(r.chrom),int(r.start),int(r.end)] for i,r in var.iterrows()]
        rh=hashlib.sha256(json.dumps({'assembly':assembly,'coordinates':'0-based-half-open','regions':rows},ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        obs=pd.DataFrame({'sample_id':name,'original_barcode':barcodes[cells]},index=[name+':'+b for b in barcodes[cells]])
        meta=dict(semantic_type='atac_insertion_counts',modality='atac',scale='raw_counts',unit='insertion',observation_unit='cell',axis='observations_by_features',species=sp,feature_namespace='assembly:chrom:start-end',feature_version='10x-1.1.0-all-nonzero-regions',normalization='none',assembly=assembly,region_set_version=name+'-1.1.0-full-nonzero-v1',coordinates='0-based-half-open',region_set_sha256=rh,chromosome_style='chr',source_sha256=sha(path),producer='cellranger-atac',producer_version='1.1.0',evidence_kind='measured',counting_rule='deduplicated_fragment_ends_in_regions')
        a=ad.AnnData(x,obs=obs,var=var,uns={'biopack':meta})
        dest=output/name;dest.mkdir();a.write_h5ad(dest/'counts.h5ad',compression='gzip')
        request=dict(protocol_version='1.0.0',contract_id='dimensionality_reduction/atac_insertion_embedding@1.0.0',inputs={'matrix':dict(path='counts.h5ad',format='h5ad',sha256=sha(dest/'counts.h5ad'),layer='X',**meta)},parameters={'n_components':30},execution=execution())
        write(dest/'request.json',request)
        write(dest/'preparation.json',dict(stage='development_full_scale_calibration',source_sha256=sha(path),source_shape=source_shape,result_shape=list(a.shape),nnz=int(x.nnz),rule='all official filtered cells with nonzero library; every nonzero original region; no downsampling',removed_zero_cells=barcodes[~cells].tolist(),removed_zero_regions=features[~regions].tolist(),evaluated_labels=False,cohort_count=1,counts_not_rederived_from_fragments=True))
        print(name,a.shape,x.nnz,flush=True)


def airway(source, output):
    counts=pd.read_csv(source/'export/counts.tsv',sep='\t',index_col=0)
    samples=pd.read_csv(source/'export/samples.tsv',sep='\t',index_col=0)
    assert list(counts.columns)==list(samples.index) and samples.cell.nunique()==4 and len(samples)==8
    raw_shape=list(counts.shape)
    keep=(counts>=10).sum(axis=1)>=3
    # This assay-wide low-expression threshold is declared before any fit.
    c=counts.loc[keep];obs=samples.copy();obs['sample_id']=obs.index;obs['donor_id']=obs.cell
    obs['source_subject_id']=obs.cell;obs['condition']=obs.dex
    meta=dict(modality='rna',scale='raw_counts',unit='fragment',observation_unit='biological_sample',species='Homo sapiens',feature_namespace='Ensembl',feature_version='GRCh37.Ensembl75',normalization='none')
    a=ad.AnnData(sparse.csr_matrix(c.T.to_numpy(dtype=np.int64)),obs=obs,var=pd.DataFrame(index=c.index));a.layers['counts']=a.X.copy();a.uns['biopack']=meta
    dest=output/'airway';dest.mkdir();a.write_h5ad(dest/'counts.h5ad',compression='gzip')
    request=dict(protocol_version='1.0.0',contract_id='differential_expression/bulk_paired_counts@1.0.0',inputs={'matrix':dict(path='counts.h5ad',format='h5ad',semantic_type='bulk_rna_counts',axis='observations_by_features',layer='counts',sha256=sha(dest/'counts.h5ad'),**meta)},parameters={'contrast':{'column':'condition','numerator':'trt','denominator':'untrt'},'alpha':0.05},execution=execution())
    write(dest/'request.json',request)
    write(dest/'preparation.json',dict(stage='development_full_scale_calibration',accession='GSE52778',source_shape_genes_samples=raw_shape,result_shape=list(a.shape),source_data_sha256=sha(source/'sources/airway.RData'),source_export_sha256=sha(source/'export/counts.tsv'),rule='all 8 samples; all genes with >=10 fragments in >=3 samples; no arbitrary truncation',excluded_gene_ids=counts.index[~keep].tolist(),donors=4,pairing='matches source cell-line identity; no independent biological proof'))
    print('airway',a.shape,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('kind',choices=['atac','airway']);p.add_argument('--source',required=True);p.add_argument('--output',required=True)
    args=p.parse_args();out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    globals()[args.kind](Path(args.source),out)

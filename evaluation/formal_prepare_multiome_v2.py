"""Full published 10x multiome matrices, sparse and source-paired, container only."""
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


def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        while b:=f.read(1024*1024):h.update(b)
    return h.hexdigest()


def save(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')
def decode(x):return [v.decode() for v in x]


def main(root,out):
    out.mkdir(exist_ok=False);receipts=[]
    for name in ('10k_PBMC_Multiome_nextgem_Chromium_X','pbmc_granulocyte_sorted_10k'):
        source=root/'downloads-01'/(name+'.h5');dest=out/name;dest.mkdir();source_sha=sha(source)
        with h5py.File(source) as f:
            m=f['matrix'];features=m['features'];barcode=decode(m['barcodes'][:]);types=np.array(decode(features['feature_type'][:]))
            assert f.attrs['software_version']=='cellranger-arc-2.0.0'
            assert set(decode(features['genome'][:]))=={'GRCh38'}
            ids=np.array(decode(features['id'][:]));symbols=np.array(decode(features['name'][:]))
            matrix=sparse.csc_matrix((m['data'][:],m['indices'][:],m['indptr'][:]),shape=tuple(m['shape'][:]))
        assert len(set(barcode))==len(barcode)
        rna=matrix[types=='Gene Expression'].T.tocsr();atac=matrix[types=='Peaks'].T.tocsr();initial=[len(barcode),rna.shape[1],atac.shape[1]]
        keep=(np.asarray(rna.sum(axis=1)).ravel()>0)&(np.asarray(atac.sum(axis=1)).ravel()>0)
        gene_keep=np.asarray(rna[keep].sum(axis=0)).ravel()>0;peak_nonzero=np.asarray(atac[keep].sum(axis=0)).ravel()>0
        all_peaks=ids[types=='Peaks'];primary=np.array([bool(re.fullmatch(r'chr(?:[1-9]|1[0-9]|2[0-2]|X|Y):[0-9]+-[0-9]+',p)) for p in all_peaks])
        peak_keep=peak_nonzero & primary
        pd.DataFrame({'source_region':all_peaks[~primary],'reason':'not_a_primary_nuclear_GRCh38_contig'}).to_csv(dest/'excluded_nonprimary_regions.tsv',sep='\t',index=False)
        rna=rna[keep][:,gene_keep];atac=atac[keep][:,peak_keep]
        kept=np.asarray(barcode)[keep];objects=[name+':'+b for b in kept]
        obs=pd.DataFrame({'sample_id':name,'capture_id':name,'source_cell_id':objects,'source_barcode':kept},index=objects)
        genes=ids[types=='Gene Expression'][gene_keep];gene_names=symbols[types=='Gene Expression'][gene_keep]
        a=ad.AnnData(X=None,obs=obs.copy(),var=pd.DataFrame({'gene_symbol':gene_names},index=genes));a.layers['counts']=rna
        rm=dict(modality='rna',scale='raw_counts',unit='molecule',observation_unit='cell',species='Homo sapiens',feature_namespace='Ensembl',feature_version='GRCh38_CellRanger_ARC_2.0.0_source_genes',normalization='none')
        a.uns['biopack']=rm;a.write_h5ad(dest/'rna.h5ad',compression='gzip')
        peaks=ids[types=='Peaks'][peak_keep];coords=[]
        for p in peaks:
            match=re.fullmatch(r'(chr[^:]+):(\d+)-(\d+)',p);assert match,p
            coords.append((match[1],int(match[2]),int(match[3])))
        regions=['GRCh38:'+str(p) for p in peaks]
        var=pd.DataFrame(coords,columns=['chrom','start','end'],index=regions);var['region_id']=regions
        rows=[[i,str(v.chrom),int(v.start),int(v.end)] for i,v in var.iterrows()]
        region_sha=hashlib.sha256(json.dumps(dict(assembly='GRCh38',coordinates='0-based-half-open',regions=rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        am=dict(semantic_type='atac_insertion_counts',modality='atac',scale='raw_counts',observation_unit='cell',unit='insertion',axis='observations_by_features',
            species='Homo sapiens',feature_namespace='assembly:chrom:start-end',feature_version=source_sha,normalization='none',assembly='GRCh38',region_set_version=source_sha,
            coordinates='0-based-half-open',counting_rule='deduplicated_fragment_ends_in_regions',evidence_kind='measured',region_set_sha256=region_sha,source_sha256=source_sha,
            producer='Cell Ranger ARC',producer_version='2.0.0',chromosome_style='chr')
        ac=ad.AnnData(atac,obs=obs.copy(),var=var);ac.uns['biopack']=am;ac.write_h5ad(dest/'atac_insertions.h5ad',compression='gzip')
        binary=atac.copy();binary.data[:]=1
        bm=dict(am,semantic_type='atac_region_presence',scale='binary',unit='region_presence',counting_rule='region_has_at_least_one_observed_count',
            source_counting_unit='insertion',binarization='observed_count_greater_than_zero')
        ab=ad.AnnData(binary,obs=obs.copy(),var=var.copy());ab.uns['biopack']=bm;ab.write_h5ad(dest/'atac_binary.h5ad',compression='gzip')
        req=dict(protocol_version='1.0.0',contract_id='dimensionality_reduction/atac_binary_embedding@1.0.0',
            inputs={'matrix':dict(bm,path='atac_binary.h5ad',format='h5ad',layer='X',sha256=sha(dest/'atac_binary.h5ad'))},
            parameters={'n_components':30},execution=dict(seed=17,cpus=4,memory_mb=12288,timeout_seconds=3600,network=False))
        save(dest/'atac_request.json',req)
        pairs=pd.DataFrame({'rna_id':objects,'atac_id':objects,'sample_id':name});pairs.to_csv(dest/'pairs.tsv',sep='\t',index=False)
        save(dest/'modalities.json',dict(rna=dict(rm,path='rna.h5ad',format='h5ad',semantic_type='rna_count_matrix',axis='observations_by_features',layer='counts',sha256=sha(dest/'rna.h5ad')),
            atac=req['inputs']['matrix'],pairs=dict(path='pairs.tsv',sha256=sha(dest/'pairs.tsv'),format='tsv',semantic_type='paired_modalities',pairing='source_verified',source='Joint feature/barcode matrix from one documented ARC capture; exact common barcode and capture identity checked against source HDF5; not independent biological authentication.')))
        receipt=dict(dataset=name,source_sha256=source_sha,initial_cells_genes_peaks=initial,retained_cells_genes_peaks=[a.n_obs,a.n_vars,ab.n_vars],
            preprocessing='All filtered source cells with both modalities nonzero; remove zero-total features. ATAC uses all observed primary nuclear GRCh38 regions (chr1-22,X,Y); excluded contigs listed, no chromosome relabeling. Binary ATAC is measured cut-site count >0. No random or top-feature truncation.',
            source_unit_basis='https://www.10xgenomics.com/support/software/cell-ranger-arc/2.0/analysis/feature-barcode-matrices',
            pairing='Same columns from a single source joint matrix; provenance/capture identity consistency, not proof of biological identity.',
            excluded_nonprimary_region_count=int((~primary).sum()),raw_matrix_request_created=False,script_sha256=sha(__file__),outputs={p.name:sha(p) for p in dest.iterdir() if p.is_file()})
        save(dest/'preparation.json',receipt);receipts.append(receipt);print(name,receipt['retained_cells_genes_peaks'],flush=True)
    save(out/'preparation.json',dict(datasets=receipts))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();main(a.root,a.output)

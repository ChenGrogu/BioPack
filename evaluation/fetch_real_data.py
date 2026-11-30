"""Download public inputs and record precise subsets, without invented metadata."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import gzip
import io
import urllib.request
import numpy as np
import pandas as pd
import anndata as ad
from scipy import sparse
from biopack.common import ROOT,sha256,write_json
from evaluation.make_fixtures import request

OUT=ROOT/'examples/data/real'

def download(url,name):
    path=OUT/name
    if not path.exists():
        with urllib.request.urlopen(url,timeout=60) as response,path.open('wb') as stream:
            while chunk:=response.read(1024*1024): stream.write(chunk)
    return path

def descriptor(path,kind,meta,layer='counts'):
    return {'path':path.name,'sha256':sha256(path),'format':'h5ad','semantic_type':kind,'axis':'observations_by_features','layer':layer,**meta}

def scrna():
    url='https://zenodo.org/records/3948150/files/pbmc3k_raw.h5ad?download=1'
    path=download(url,'pbmc3k_raw.h5ad'); original=ad.read_h5ad(path)
    # Select without cell labels: first 128 cells, first 512 genes detected in these cells.
    a=original[:128,:].copy(); selected=np.flatnonzero(np.asarray((a.X>0).sum(0)).ravel()>0)[:512]; a=a[:,selected].copy()
    a.var_names_make_unique(); a.obs['sample_id']='pbmc3k-donor'; a.layers['counts']=a.X.copy()
    meta={'modality':'rna','scale':'raw_counts','unit':'molecule','observation_unit':'cell','species':'Homo sapiens','feature_namespace':'symbol','feature_version':'10x-pbmc3k-original','normalization':'none'}
    a.uns['biopack']=meta; target=OUT/'pbmc3k-subset.h5ad'; a.write_h5ad(target)
    d=descriptor(target,'rna_count_matrix',meta)
    write_json(OUT/'scrna-qc.json',request('cell_qc/rna_counts',{'matrix':d},{'min_counts':1,'min_genes':1}))
    write_json(OUT/'scrna-normalize.json',request('expression_normalization/library_log1p',{'matrix':d},{'target_sum':10000}))
    return {'source':url,'source_sha256':sha256(path),'subset':str(target.relative_to(ROOT)),'subset_sha256':sha256(target),'selection':'first 128 cells; first 512 genes with nonzero counts in selected cells; no labels used','shape':list(a.shape),'limitations':'Single donor, small selected feature subset; no biological-replicate or annotation accuracy claims'}

def bulk_rna():
    base='https://raw.githubusercontent.com/bioc/pasilla/3c91e8df8add3549129e46b7a7a078fda4e2755a/inst/extdata/'
    path=download(base+'pasilla_gene_counts.tsv','pasilla_gene_counts.tsv')
    samplepath=download(base+'pasilla_sample_annotation.csv','pasilla_sample_annotation.csv')
    counts=pd.read_csv(path,sep='\t',index_col=0); samples=pd.read_csv(samplepath,index_col=0)
    samples.index=samples.index.str.replace('fb','',regex=False)
    # Keep paired-end libraries only to avoid confounding library type in the condition-only model.
    samples=samples[samples['type']=='paired-end'].copy(); counts=counts.loc[:,samples.index]
    counts=counts.loc[(counts>=10).sum(axis=1)>=2].iloc[:300]
    obs=pd.DataFrame({'sample_id':samples.index,'donor_id':samples.index,'condition':samples.condition},index=samples.index)
    a=ad.AnnData(sparse.csr_matrix(counts.T.to_numpy()),obs=obs,var=pd.DataFrame(index=counts.index)); a.layers['counts']=a.X.copy()
    meta={'modality':'rna','scale':'raw_counts','unit':'fragment','observation_unit':'biological_sample','species':'Drosophila melanogaster','feature_namespace':'FlyBase','feature_version':'pasilla-3c91e8d','normalization':'none'}
    a.uns['biopack']=meta; target=OUT/'pasilla-subset.h5ad'; a.write_h5ad(target)
    write_json(OUT/'bulk-rna.json',request('differential_expression/bulk_counts',{'matrix':descriptor(target,'bulk_rna_counts',meta)},{'contrast':{'column':'condition','numerator':'treated','denominator':'untreated'},'alpha':0.05}))
    return {'source':base,'source_sha256':sha256(path),'sample_annotation_sha256':sha256(samplepath),'subset_sha256':sha256(target),'shape':list(a.shape),'selection':'paired-end samples only; first 300 genes with >=10 counts in >=2 samples','limitations':'Small gene subset; independent experimental cultures stored in donor_id as biological replicate identifiers, not human donors'}

def scatac():
    base='https://cf.10xgenomics.com/samples/cell-atac/2.0.0/atac_pbmc_500_nextgem/atac_pbmc_500_nextgem_'
    url=base+'fragments.tsv.gz'; lines=[]
    # Stream a bounded genomic prefix, not a fake whole-dataset checksum.
    with urllib.request.urlopen(url,timeout=60) as response:
        with gzip.GzipFile(fileobj=response) as gz:
            for line in io.TextIOWrapper(gz):
                if line.startswith('#'): continue
                fields=line.rstrip().split('\t')
                if fields[0]!='chr1':
                    if lines: break
                    continue
                lines.append(fields[:5])
                if len(lines)>=20000: break
    f=pd.DataFrame(lines,columns=['chrom','start','end','barcode','multiplicity']); f[['start','end','multiplicity']]=f[['start','end','multiplicity']].astype(int)
    selected=f.barcode.value_counts().head(64).index; f=f[f.barcode.isin(selected)].sort_values(['chrom','start','end','barcode'])
    path=OUT/'atac-fragments-subset.tsv'; f.to_csv(path,sep='\t',index=False,header=False)
    cells=pd.DataFrame({'object_id':sorted(selected),'sample_id':'atac-pbmc500-donor','barcode_namespace':'10x-atac-pbmc500-v1'}); cp=OUT/'atac-cells.tsv'; cells.to_csv(cp,sep='\t',index=False)
    # Fixed genomic windows are regions, not called peaks. FRiP isn't claimed for these windows.
    starts=sorted(set((f.start//5000*5000).tolist()))
    rp=OUT/'atac-regions.bed'; pd.DataFrame([['chr1',s,s+5000,f'GRCh37:chr1:{s}-{s+5000}'] for s in starts]).to_csv(rp,sep='\t',index=False,header=False)
    fd={'path':path.name,'sha256':sha256(path),'format':'tsv','semantic_type':'atac_fragments','assembly':'GRCh37','coordinates':'0-based-half-open','chromosome_style':'chr','barcode_namespace':'10x-atac-pbmc500-v1','sorted':True,'index':None,'duplicates':'collapsed','tn5_shift':'applied'}
    rd={'path':rp.name,'sha256':sha256(rp),'format':'bed','semantic_type':'genomic_intervals','assembly':'GRCh37','coordinates':'0-based-half-open','chromosome_style':'chr','region_set_version':'fixed-5kb-chr1-prefix-v1'}
    cd={'path':cp.name,'sha256':sha256(cp),'format':'tsv','semantic_type':'cell_metadata'}
    write_json(OUT/'scatac-regions.json',request('region_quantification/scatac_fragment_counts',{'fragments':fd,'regions':rd,'cells':cd},{}))
    return {'source':url,'full_source_sha256':None,'subset_sha256':sha256(path),'selection':'First 20000 chr1 records; 64 most frequent barcodes in prefix; lexicographic sorted; fixed 5kb regions','fragments':len(f),'limitations':'Genomic prefix and selected barcodes; no whole-genome QC, FRiP in called peaks, peak calling or full-scale performance claim; barcode selection is not validated cell calling'}

def main():
    OUT.mkdir(parents=True,exist_ok=True); records={}
    for name,func in [('scrna',scrna),('bulk_rna',bulk_rna),('scatac',scatac)]:
        try: records[name]={'status':'passed',**func()}
        except Exception as exc: records[name]={'status':'failed','reason':str(exc)}
        write_json(OUT/'data-provenance.json',records); print(name,records[name]['status'],records[name].get('reason',''),flush=True)
if __name__=='__main__': main()

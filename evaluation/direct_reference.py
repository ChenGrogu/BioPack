"""Independent calls to upstream methods; never imports biopack.methods.

Tolerances fixed here before comparing: exact labels, 1e-8 relative / 1e-10
absolute for deterministic embeddings; 1e-6 / 1e-8 for DE across platforms.
"""
from pathlib import Path
import sys
import os
import platform
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
import anndata as ad
from biopack.common import ROOT,read_json,write_json,resolve

def main():
    latest=read_json(ROOT/'artifacts/latest-docker.json'); records=read_json(ROOT/latest['evidence'].replace('\\','/')); results=[]
    for rec in records:
        if rec['status']!='passed': continue
        tool=rec['tool']; reqpath=ROOT/rec['request']; req=read_json(reqpath); out=ROOT/rec['output'].replace('\\','/')
        def load(role):
            d=req['inputs'][role]; a=ad.read_h5ad(resolve(reqpath.parent,d['path'])); return a,a.X if d['layer']=='X' else a.layers[d['layer']]
        try:
            if tool in ('sklearn-knn','sklearn-centroid'):
                from sklearn.neighbors import KNeighborsClassifier,NearestCentroid
                q,qx=load('query'); r,rx=load('reference')
                cls=KNeighborsClassifier(n_neighbors=1,algorithm='brute') if tool=='sklearn-knn' else NearestCentroid()
                expected=cls.fit(rx,r.obs.label.astype(str)).predict(qx)
                actual=pd.read_csv(out/'core.tsv',sep='\t'); np.testing.assert_array_equal(actual.label,expected)
            elif tool in ('sklearn-svd','sklearn-nmf'):
                from sklearn.decomposition import TruncatedSVD,NMF
                a,x=load('matrix'); p=req['parameters']
                cls=TruncatedSVD(n_components=p['n_components'],random_state=p['seed']) if tool=='sklearn-svd' else NMF(n_components=p['n_components'],random_state=p['seed'],init='nndsvda',max_iter=500)
                expected=cls.fit_transform(x); actual=ad.read_h5ad(out/'core.h5ad').X
                np.testing.assert_allclose(actual,expected,rtol=1e-8,atol=1e-10)
            elif tool=='pydeseq2-rna':
                from pydeseq2.dds import DeseqDataSet
                from pydeseq2.ds import DeseqStats
                a,x=load('matrix'); c=req['parameters']['contrast']
                counts=pd.DataFrame(x.toarray(),index=a.obs_names,columns=a.var_names).astype(int)
                dds=DeseqDataSet(counts=counts,metadata=a.obs,design='~condition',refit_cooks=True,n_cpus=1); dds.deseq2()
                ds=DeseqStats(dds,contrast=['condition',c['numerator'],c['denominator']],alpha=req['parameters']['alpha'],n_cpus=1); ds.summary()
                actual=pd.read_csv(out/'core.tsv',sep='\t').set_index('feature_id')
                for col,original in [('effect','log2FoldChange'),('statistic','stat'),('pvalue','pvalue'),('padj','padj')]:
                    np.testing.assert_allclose(actual[col],ds.results_df.loc[actual.index,original],rtol=1e-6,atol=1e-8,equal_nan=True)
            elif tool=='edger-rna':
                import subprocess,tempfile
                a,x=load('matrix')
                with tempfile.TemporaryDirectory() as temp:
                    folder=Path(temp); counts=folder/'counts.tsv'; design=folder/'design.tsv'; reference=folder/'reference.tsv'
                    pd.DataFrame(x.toarray().T,index=a.var_names,columns=a.obs_names).to_csv(counts,sep='\t')
                    a.obs.to_csv(design,sep='\t')
                    subprocess.run(['Rscript',str(ROOT/'evaluation/edger_direct_reference.R'),str(counts),str(design),str(reference)],check=True)
                    expected=pd.read_csv(reference,sep='\t',index_col=0)
                actual=pd.read_csv(out/'core.tsv',sep='\t').set_index('feature_id')
                for col,original in [('effect','logFC'),('statistic','F'),('pvalue','PValue'),('padj','FDR')]:
                    np.testing.assert_allclose(actual[col],expected.loc[actual.index,original],rtol=1e-6,atol=1e-8,equal_nan=True)
            elif tool in ('scanpy-qc','scanpy-normalize'):
                import scanpy as sc
                a,x=load('matrix'); b=ad.AnnData(x.copy().astype(float))
                if tool=='scanpy-qc':
                    expected,_=sc.pp.calculate_qc_metrics(b,percent_top=None,log1p=False,inplace=False)
                    actual=pd.read_csv(out/'core.tsv',sep='\t'); np.testing.assert_allclose(actual.total_counts,expected.total_counts); np.testing.assert_array_equal(actual.n_genes,expected.n_genes_by_counts)
                else:
                    sc.pp.normalize_total(b,target_sum=req['parameters']['target_sum']); sc.pp.log1p(b)
                    actual=ad.read_h5ad(out/'core.h5ad').X
                    np.testing.assert_allclose(actual.toarray(),b.X.toarray(),rtol=1e-6,atol=1e-8)
            else: continue
            results.append({'tool':tool,'status':'passed','adapter_evidence':rec['output'],'reference_runtime':platform.platform(),'comparison':'direct upstream call, no adapter import','tolerance':'labels exact; embedding rtol1e-8 atol1e-10; DE/transforms rtol1e-6 atol1e-8'})
        except Exception as exc: results.append({'tool':tool,'status':'failed','reason':str(exc)})
    write_json(Path(os.environ.get('BIOPACK_REFERENCE_OUTPUT',ROOT/'artifacts/direct-reference.json')),results)
    print([(x['tool'],x['status']) for x in results])
if __name__=='__main__': main()

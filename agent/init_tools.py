from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,write_json

METHODS=[
 ('scanpy-qc','cell_qc/rna_counts','scanpy_qc','scanpy','1.11.2','scanpy.pp.calculate_qc_metrics'),
 ('scanpy-normalize','expression_normalization/library_log1p','scanpy_normalize','scanpy','1.11.2','scanpy.pp.normalize_total;scanpy.pp.log1p'),
 ('scanpy-hvg','feature_selection/rna_log_hvg','scanpy_hvg','scanpy','1.11.2','scanpy.pp.highly_variable_genes'),
 ('sklearn-svd','dimensionality_reduction/atac_tfidf_embedding','svd','scikit-learn','1.6.1','sklearn.decomposition.TruncatedSVD'),
 ('sklearn-nmf','dimensionality_reduction/atac_tfidf_embedding','nmf','scikit-learn','1.6.1','sklearn.decomposition.NMF'),
 ('sklearn-kmeans','cell_clustering/embedding_partition','kmeans','scikit-learn','1.6.1','sklearn.cluster.KMeans'),
 ('sklearn-centroid','cell_annotation/reference_transfer','nearest_centroid','scikit-learn','1.6.1','sklearn.neighbors.NearestCentroid'),
 ('sklearn-knn','cell_annotation/reference_transfer','nearest_neighbor','scikit-learn','1.6.1','sklearn.neighbors.KNeighborsClassifier'),
 ('pydeseq2-rna','differential_expression/bulk_counts','deseq2','pydeseq2','0.5.2','pydeseq2.dds.DeseqDataSet;pydeseq2.ds.DeseqStats'),
 ('pydeseq2-atac','differential_accessibility/bulk_region_counts','deseq2','pydeseq2','0.5.2','pydeseq2.dds.DeseqDataSet;pydeseq2.ds.DeseqStats'),
 ('edger-rna','differential_expression/bulk_counts','edger','edgeR','4.4.2','edgeR::glmQLFit;edgeR::glmQLFTest'),
 ('edger-atac','differential_accessibility/bulk_region_counts','edger','edgeR','4.4.2','edgeR::glmQLFit;edgeR::glmQLFTest'),
 ('biopack-tfidf','accessibility_normalization/tfidf','tfidf','biopack','0.1.0','biopack.methods.tfidf'),
 ('biopack-pseudobulk','pseudobulk_aggregation/rna_counts','aggregate','biopack','0.1.0','biopack.methods.aggregate'),
 ('biopack-region-counts','region_quantification/scatac_fragment_counts','fragment_counts','biopack','0.1.0','biopack.methods.fragment_counts'),
 ('biopack-atac-qc','atac_qc/fragment_peak_qc','atac_qc','biopack','0.1.0','biopack.methods.atac_qc'),
 ('biopack-peak-union','peak_set_construction/interval_union','interval_union','biopack','0.1.0','biopack.methods.interval_union'),
 ('scipy-ora','functional_enrichment/overrepresentation','ora','scipy','1.15.3','scipy.stats.hypergeom.sf;scipy.stats.false_discovery_control')]

def main():
    records=[]
    for name,cid,entry,package,version,original in METHODS:
        records.append({'tool_id':name,'contract_id':cid+'@1.0.0','adapter':f'biopack.methods:{entry}','adapter_version':'0.1.0','package':package,'version':version,'original_entrypoint':original,'source':{'url':{'scanpy':'https://github.com/scverse/scanpy','scikit-learn':'https://github.com/scikit-learn/scikit-learn','pydeseq2':'https://github.com/owkin/PyDESeq2','scipy':'https://github.com/scipy/scipy','biopack':'local:biopack','edgeR':'https://bioconductor.org/packages/edgeR/'}[package],'version':version},'status':'adapted_not_validated','origin':'project_reference_implementation' if package=='biopack' else 'upstream_adapter','assets':[],'image':'biopack/core:0.1.0','sif':None,'runtime_validation':{'docker':'not_run','apptainer':'not_run','singularity':'not_run'}})
    write_json(ROOT/'tools/registry.json',{'tools':records})
if __name__=='__main__': main()

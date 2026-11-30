"""Native upstream fits for the additive independent-sample interface."""
from pathlib import Path
import subprocess
import tempfile
import numpy as np
import pandas as pd
from scipy import sparse
from biopack.methods import emit


def deseq2(request,data,output):
    from pydeseq2.dds import DeseqDataSet
    from pydeseq2.ds import DeseqStats
    a,x=data['matrix'];design=data['design']
    counts=pd.DataFrame(x.toarray() if sparse.issparse(x) else x,index=a.obs_names,columns=a.var_names).astype('int64')
    model=DeseqDataSet(counts=counts,metadata=a.obs,design=design,refit_cooks=True,n_cpus=request['execution']['cpus'])
    model.deseq2()
    stats=DeseqStats(model,contrast=data['contrast_vector'],alpha=request['parameters']['alpha'],n_cpus=request['execution']['cpus'])
    stats.summary();tab=stats.results_df.reindex(a.var_names)
    core=pd.DataFrame({'feature_id':a.var_names,'effect':tab.log2FoldChange.to_numpy(),'effect_kind':'log2_fold_change',
        'statistic':tab.stat.to_numpy(),'pvalue':tab.pvalue.to_numpy(),'padj':tab.padj.to_numpy(),
        'test_status':np.where(tab.padj.notna(),'tested','filtered_or_unestimable')})
    design.to_csv(output/'design.tsv',sep='\t',index=True)
    return emit(core,output,'differential_features'),[{'design_encoding':data['design_encoding'],'contrast':request['parameters']['contrast'],
        'numeric_contrast':data['contrast_vector'].tolist(),'normalization':'DESeq2 median-of-ratios','statistic_kind':'Wald z',
        'correction':'BH over method-eligible features; native independent filtering and Cook handling retained','input_unit':request['inputs']['matrix']['unit']}]


def edger(request,data,output):
    a,x=data['matrix']
    with tempfile.TemporaryDirectory(dir='/work',prefix='edger-design-') as temp:
        root=Path(temp)
        pd.DataFrame((x.toarray() if sparse.issparse(x) else x).T,index=a.var_names,columns=a.obs_names).to_csv(root/'counts.tsv',sep='\t')
        data['design'].to_csv(root/'design.tsv',sep='\t')
        pd.DataFrame({'value':data['contrast_vector']}).to_csv(root/'contrast.tsv',sep='\t',index=False)
        cmd=['Rscript','--vanilla','/opt/biopack/helpers/bulk_design_edger.R',str(root),str(output)]
        with (output/'logs/edger.log').open('w') as log:subprocess.run(cmd,check=True,stdout=log,stderr=subprocess.STDOUT)
    core=pd.read_csv(output/'native.tsv',sep='\t')
    data['design'].to_csv(output/'design.tsv',sep='\t',index=True)
    return emit(core,output,'differential_features'),[{'design_encoding':data['design_encoding'],'contrast':request['parameters']['contrast'],
        'numeric_contrast':data['contrast_vector'].tolist(),'normalization':'TMM','statistic_kind':'quasi-likelihood F',
        'correction':'BH over all supplied features','input_unit':request['inputs']['matrix']['unit']}]

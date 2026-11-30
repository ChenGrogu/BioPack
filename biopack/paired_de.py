"""Complete two-condition paired bulk RNA mode, using original upstream fits.

Separate from the independent-sample mode. No algorithm-specific branching in
the scheduler; each tool uses its own registered adapter entry point.
"""
import tempfile
from pathlib import Path
import subprocess
import numpy as np
import pandas as pd
from scipy import sparse
from biopack.common import require, resolve, sha256
from biopack.validation import matrix, ids
from biopack.methods import emit


def validate(request, base):
    d=request['inputs']['matrix'];path=resolve(base,d['path'])
    require(path.is_file(),'E_INPUT_MISSING','Missing count matrix')
    require(sha256(path)==d['sha256'],'E_CHECKSUM','Matrix checksum mismatch')
    a,x=matrix(d,base)
    require({'donor_id','condition','source_subject_id'}<=set(a.obs),'E_DESIGN','Paired mode needs donor, condition and source subject identity')
    for key in ('donor_id','condition','source_subject_id'):
        require(a.obs[key].notna().all() and a.obs[key].astype(str).str.strip().ne('').all(),'E_DESIGN','Missing paired design values')
    ids(a.obs.sample_id,'sample IDs')
    require(list(a.obs.sample_id.astype(str))==list(a.obs_names),'E_ID','Sample order differs from observation IDs')
    c=request['parameters']['contrast']
    require(c['numerator']!=c['denominator'] and set(a.obs.condition)=={c['numerator'],c['denominator']},'E_CONTRAST','Exactly two specified conditions required')
    require(a.obs.donor_id.nunique()>=3,'E_REPLICATES','At least three complete biological pairs required')
    pairs=pd.crosstab(a.obs.donor_id,a.obs.condition)
    require(pairs.shape[1]==2 and pairs.eq(1).all().all(),'E_PAIRING','Exactly one sample per donor per condition required')
    require(a.obs.groupby('donor_id',observed=True).source_subject_id.nunique().eq(1).all() and
            a.obs.groupby('source_subject_id',observed=True).donor_id.nunique().eq(1).all(),
            'E_PAIRING','Pairing contradicts supplied source subject identities')
    require('batch' not in a.obs or a.obs.batch.nunique()==1,'E_DESIGN','Additional batch covariates are not supported in this mode')
    design=np.column_stack([np.ones(a.n_obs),pd.get_dummies(a.obs.donor_id,drop_first=True,dtype=float),
                            a.obs.condition.eq(c['numerator']).astype(float)])
    require(np.linalg.matrix_rank(design)==design.shape[1] and a.n_obs>design.shape[1],'E_DESIGN','Nonestimable paired contrast')
    require(a.n_obs*a.n_vars<=20_000_000,'E_RESOURCE','Bounded dense conversion required by downstream methods')
    require((np.asarray(x.sum(axis=1)).ravel()>0).all(),'E_ZERO_LIBRARY','Zero count library')
    return {'matrix':(a,x)}


def deseq2(request, data, output):
    from pydeseq2.dds import DeseqDataSet
    from pydeseq2.ds import DeseqStats
    a,x=data['matrix'];c=request['parameters']['contrast']
    counts=pd.DataFrame(x.toarray() if sparse.issparse(x) else x,index=a.obs_names,columns=a.var_names).astype(int)
    dds=DeseqDataSet(counts=counts,metadata=a.obs,design='~donor_id + condition',refit_cooks=True,n_cpus=request['execution']['cpus'])
    dds.deseq2()
    stats=DeseqStats(dds,contrast=['condition',c['numerator'],c['denominator']],alpha=request['parameters']['alpha'],n_cpus=request['execution']['cpus'])
    stats.summary();r=stats.results_df.reindex(a.var_names)
    frame=pd.DataFrame({'feature_id':a.var_names,'effect':r.log2FoldChange.to_numpy(),'effect_kind':'log2_fold_change',
                        'statistic':r.stat.to_numpy(),'pvalue':r.pvalue.to_numpy(),'padj':r.padj.to_numpy(),
                        'test_status':np.where(r.padj.notna(),'tested','filtered_or_unestimable')})
    return emit(frame,output,'differential_features'),[{'design':'~donor_id + condition','contrast':c,
        'biological_pairs':a.obs.donor_id.nunique(),'pairing_verification':'consistency_with_supplied_source_subjects_only',
        'correction':'BH over method eligible features','statistic_kind':'Wald z'}]


def edger(request, data, output):
    a,x=data['matrix'];c=request['parameters']['contrast']
    with tempfile.TemporaryDirectory(prefix='biopack-paired-') as temp:
        folder=Path(temp)
        pd.DataFrame((x.toarray() if sparse.issparse(x) else x).T,index=a.var_names,columns=a.obs_names).to_csv(folder/'counts.tsv',sep='\t')
        a.obs.to_csv(folder/'samples.tsv',sep='\t')
        r=subprocess.run(['Rscript',str(Path(__file__).with_name('paired_edger.R')),str(folder/'counts.tsv'),
            str(folder/'samples.tsv'),c['denominator'],c['numerator'],str(folder/'result.tsv')],capture_output=True,text=True,check=True)
        print(r.stdout); print(r.stderr)
        table=pd.read_csv(folder/'result.tsv',sep='\t').set_index('feature_id').reindex(a.var_names).reset_index(names='feature_id')
    return emit(table,output,'differential_features'),[{'design':'~donor_id + condition','contrast':c,
        'biological_pairs':a.obs.donor_id.nunique(),'normalization':'TMM','statistic_kind':'quasi-likelihood F',
        'correction':'BH over supplied features','pairing_verification':'consistency_with_supplied_source_subjects_only','versions':r.stdout.strip()}]

"""Evaluator-only label checks and descriptive annotation metrics.

Reference labels are method inputs; query labels stay in separately pinned
evaluation files and are never mounted into analysis containers.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from biopack.common import require,resolve,sha256,read_json

QUERY_COLUMNS={'sample_id','donor_id','source_cell_id'}
SEMANTIC_FIELDS={'modality','scale','unit','observation_unit','species','feature_namespace','feature_version','normalization'}


def check_split(query,reference,truth):
    require(set(query.obs.columns)==QUERY_COLUMNS,'E_EVAL_LEAK','Query obs must contain only permitted identity fields')
    require(query.raw is None and not query.layers and not query.obsm and not query.obsp and
            set(query.uns)=={'biopack'},'E_EVAL_LEAK','Query contains extra payload outside the evaluation input policy')
    require(set(query.uns['biopack'])==SEMANTIC_FIELDS and
            all(isinstance(value,str) for value in query.uns['biopack'].values()),
            'E_EVAL_LEAK','Query semantic metadata must contain only scalar identity/scale declarations')
    require(not query.varm and not query.varp,'E_EVAL_LEAK','Query contains extra feature-level payload')
    require(set(query.var.columns)=={'gene_symbol'},'E_EVAL_LEAK','Query feature metadata exceeds allowed identity fields')
    require(query.obs_names.is_unique and reference.obs_names.is_unique,'E_ID','Duplicate cell IDs')
    require(not set(query.obs_names)&set(reference.obs_names),'E_EVAL_SPLIT','Reference/query cells overlap')
    require({'sample_id','donor_id','source_cell_id','label'}<=set(reference.obs),'E_EVAL_SPLIT','Reference identity/labels missing')
    require(not set(query.obs.donor_id)&set(reference.obs.donor_id),'E_EVAL_SPLIT','Reference/query donors overlap')
    for a in (query,reference):
        require(a.obs.donor_id.notna().all() and a.obs.donor_id.astype(str).str.strip().ne('').all(),'E_EVAL_SPLIT','Empty donor ID')
        require(list(a.obs.source_cell_id)==list(a.obs_names),'E_EVAL_SPLIT','Source cell IDs differ from declared identity')
    require({'object_id','donor_id','label','label_status'}<=set(truth),'E_EVAL_TRUTH','Missing evaluator truth columns')
    require(truth.object_id.is_unique and list(truth.object_id)==list(query.obs_names),'E_EVAL_TRUTH','Truth IDs/order must exactly match query')
    require(list(truth.donor_id)==list(query.obs.donor_id),'E_EVAL_TRUTH','Truth/source donor conflict')
    require(truth.label_status.isin(['available','unavailable']).all(),'E_EVAL_TRUTH','Unknown label availability')
    require(truth.label.notna().all() and truth.loc[truth.label_status=='available','label'].astype(str).str.strip().ne('').all() and
            truth.loc[truth.label_status=='unavailable','label'].eq('').all(),'E_EVAL_TRUTH','Inconsistent missing labels')
    require(query.var_names.equals(reference.var_names),'E_FEATURES','Reference/query feature order differs')
    return True


def score(table,truth,reference_labels):
    table=table.reset_index(drop=True);truth=truth.reset_index(drop=True)
    require({'object_id','label','assignment_status','score','score_kind'}<=set(table),'E_METRIC','Annotation fields missing')
    require(table.object_id.is_unique and list(table.object_id)==list(truth.object_id),'E_METRIC','Prediction IDs/order differ from query truth')
    require(table.assignment_status.isin(['assigned','unassigned']).all(),'E_METRIC','Unknown assignment status')
    assigned=table.assignment_status.eq('assigned')
    require(set(table.loc[assigned,'label'])<=set(reference_labels),'E_METRIC','Invented annotation label')
    require(table.loc[~assigned,'label'].eq('').all(),'E_METRIC','Unassigned labels must be empty')
    require(table.score_kind.notna().all() and table.score_kind.astype(str).str.strip().ne('').all(),'E_METRIC','Missing score meaning')
    values=pd.to_numeric(table.score.where(table.score.ne(''),np.nan),errors='coerce')
    require(values.notna().eq(table.score.ne('')).all() and np.isfinite(values.dropna()).all(),'E_METRIC','Invalid numeric annotation score')
    require(table.loc[table.score_kind.eq('not_available'),'score'].eq('').all(),'E_METRIC','Unavailable score must be empty')
    available=truth.label_status.eq('available')
    require(available.any(),'E_EVAL_TRUTH','No available query labels')
    actual=truth.loc[available,'label'].to_numpy();pred=table.loc[available,'label'].to_numpy()
    vocab=sorted((set(actual)|set(pred))-{''}); per_class=[]
    for label in vocab:
        tp=int(np.sum((actual==label)&(pred==label)))
        fp=int(np.sum((actual!=label)&(pred==label)));fn=int(np.sum((actual==label)&(pred!=label)))
        support=int(np.sum(actual==label))
        per_class.append({'label':label,'support':support,'tp':tp,'fp':fp,'fn':fn,'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0,'recall':tp/support if support else None})
    seen=[x['recall'] for x in per_class if x['support']]
    covered=assigned[available].to_numpy()
    return {'semantic_type':'agreement_with_published_annotation','query_count':len(truth),'labeled_query_count':int(available.sum()),
        'unlabeled_query_count':int((~available).sum()),'assigned_count':int(assigned.sum()),'assignment_coverage':float(assigned.mean()),
        'accuracy_all_labeled':float(np.mean(actual==pred)),'balanced_accuracy':float(np.mean(seen)),
        'macro_f1':float(np.mean([x['f1'] for x in per_class])),
        'accuracy_on_assigned_labeled':float(np.mean(actual[covered]==pred[covered])) if covered.any() else None,
        'per_class':per_class,'unassigned_policy':'Count as incorrect for each labeled query; never drop from accuracy/recall denominator',
        'macro_f1_vocabulary':'Union of published truth and assigned predicted labels among labeled queries; empty abstention is not a biological class',
        'interpretation':'Agreement with source annotations, not experimentally established biological truth'}


def annotation_agreement(request,data,result,output,parameters,*,assets):
    require(set(parameters)=={'truth_asset'},'E_METRIC','Expected a named evaluator truth index')
    require(parameters['truth_asset'] in assets,'E_METRIC','Evaluator asset missing')
    item=assets[parameters['truth_asset']];path=Path(item['path'])
    require(sha256(path)==item['sha256'],'E_CHECKSUM','Evaluator truth index changed')
    truth_index=read_json(path)
    key=request['inputs']['query']['sha256']
    require(key in truth_index,'E_EVAL_TRUTH','No truth record for this exact query input')
    entry=truth_index[key];name=entry['asset']
    require(name in assets,'E_EVAL_TRUTH','Query truth table not frozen as evaluator asset')
    truth_file=Path(assets[name]['path'])
    require(sha256(truth_file)==assets[name]['sha256'],'E_CHECKSUM','Query truth table changed')
    truth=pd.read_csv(truth_file,sep='\t',dtype=str,keep_default_na=False)
    query=data['query'][0];reference=data['reference'][0];check_split(query,reference,truth)
    core=result['outputs']['core'];core_path=resolve(output,core['path'])
    require(core_path.is_relative_to(Path(output).resolve()) and core['semantic_type']=='annotations' and sha256(core_path)==core['sha256'],
            'E_METRIC','Wrong annotation result path/type/checksum')
    table=pd.read_csv(core_path,sep='\t',dtype=str,keep_default_na=False)
    return score(table,truth,reference.obs.label.astype(str))

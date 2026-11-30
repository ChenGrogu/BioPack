"""Version 2 reference annotation: explicit abstention and score missingness.

Version 1 validators remain frozen. This version has independently tested,
stricter input and output rules rather than changing historical acceptance.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from biopack.common import require,resolve,sha256
from biopack.validation import matrix


def validate(request,base):
    loaded={}
    for role in ('query','reference'):
        desc=request['inputs'][role];path=resolve(base,desc['path'])
        require(path.is_file(),'E_INPUT_MISSING','Missing '+role)
        require(sha256(path)==desc['sha256'],'E_CHECKSUM','Changed '+role)
        loaded[role]=matrix(desc,base)
        require(all(isinstance(value,str) and bool(value.strip()) for value in loaded[role][0].obs.sample_id),
                'E_ID','obs.sample_id must contain nonempty strings')
    q,_=loaded['query'];r,_=loaded['reference']
    require(q.var_names.equals(r.var_names),'E_FEATURES','Reference/query gene identity or order differs')
    require('label' in r.obs and r.obs.label.notna().all() and r.obs.label.map(lambda x:isinstance(x,str) and bool(x.strip())).all(),'E_LABELS','Reference labels must be nonempty strings')
    for key in ('species','feature_namespace','feature_version','normalization','scale','unit'):
        require(request['inputs']['query'][key]==request['inputs']['reference'][key],'E_SEMANTICS','Reference/query '+key+' differs')
    return loaded


def validate_output(request,loaded,output,base):
    path=resolve(base,output['path'])
    require(path.is_relative_to(Path(base).resolve()) and path.is_file(),'E_OUTPUT','Output must be inside result directory')
    require(sha256(path)==output['sha256'],'E_OUTPUT','Output checksum differs')
    tab=pd.read_csv(path,sep='\t',dtype=str,keep_default_na=False)
    require({'object_id','label','assignment_status','score','score_kind'}<=set(tab),'E_OUTPUT','Missing annotation fields')
    require(tab.object_id.is_unique and list(tab.object_id)==list(loaded['query'][0].obs_names),'E_OUTPUT','Retain every query identity exactly once, in order')
    require(tab.assignment_status.isin(['assigned','unassigned']).all(),'E_OUTPUT','Unknown assignment status')
    assigned=tab.assignment_status.eq('assigned')
    require(tab.loc[assigned,'label'].str.strip().ne('').all() and set(tab.loc[assigned,'label'])<=set(loaded['reference'][0].obs.label),'E_OUTPUT','Assigned label is absent from reference')
    require(tab.loc[~assigned,'label'].eq('').all(),'E_OUTPUT','An unassigned result must have an empty label')
    require(tab.score_kind.str.strip().ne('').all(),'E_OUTPUT','Score meaning missing')
    present=tab.score.ne('');numeric=pd.to_numeric(tab.score.replace('',np.nan),errors='coerce')
    require(numeric.notna().eq(present).all() and np.isfinite(numeric.dropna()).all(),'E_OUTPUT','Invalid or nonfinite score')
    require(tab.score_kind.eq('not_available').equals(~present),'E_OUTPUT','Score missingness must agree with not_available meaning')
    return True

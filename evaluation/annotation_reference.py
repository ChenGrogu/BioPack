"""Independent original-library reference. Execute only inside the pinned image.

No BioPack imports or calls to its adapter; exact identity/label comparison.
The fixed baselines emit no quantitative confidence score.
"""
import argparse
import importlib.metadata
import json
from pathlib import Path
import anndata as ad
import pandas as pd
from sklearn.neighbors import NearestCentroid,KNeighborsClassifier


def main():
    p=argparse.ArgumentParser();p.add_argument('--method',choices=['centroid','knn'],required=True)
    p.add_argument('--request',required=True);p.add_argument('--actual',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    if not Path('/.dockerenv').is_file():raise RuntimeError('This scientific reference must run in a container')
    if importlib.metadata.version('scikit-learn')!='1.6.1':raise RuntimeError('Unexpected scikit-learn version')
    reqpath=Path(a.request);req=json.loads(reqpath.read_text());data={}
    for name,item in req['inputs'].items():
        itempath=Path(item['path']);itempath=itempath if itempath.is_absolute() else reqpath.parent/itempath
        data[name]=ad.read_h5ad(itempath)
    q=data['query'];r=data['reference']
    if not q.var_names.equals(r.var_names):raise ValueError('Feature identity/order differs')
    model=NearestCentroid() if a.method=='centroid' else KNeighborsClassifier(n_neighbors=1,algorithm='brute')
    model.fit(r.X,r.obs.label.astype(str));prediction=model.predict(q.X)
    expected=pd.DataFrame({'object_id':q.obs_names,'label':prediction,'assignment_status':'assigned','score':'','score_kind':'not_available'})
    actual=pd.read_csv(a.actual,sep='\t',dtype=str,keep_default_na=False)
    columns=list(expected.columns)
    ok=set(columns)<=set(actual) and actual[columns].equals(expected)
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True);expected.to_csv(out/'original.tsv',sep='\t',index=False)
    receipt={'status':'passed' if ok else 'failed','comparison':'Exact object order, labels, assignment status, null scores and score_kind; no numerical tolerance','observations':len(q),'package_version':importlib.metadata.version('scikit-learn'),'adapter_imported':False}
    (out/'comparison.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    if not ok:raise RuntimeError('Original-method comparison failed')


if __name__=='__main__':main()

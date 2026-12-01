"""Additional complete biological cohorts to expose example-size hard-coding.

The primary full-deposition cases remain unchanged. No simulated counts, arbitrary
cell/gene sampling or synthetic labels. All transformations execute in a container.
"""
from pathlib import Path
from datetime import datetime,timezone
import sys,time
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc13'
sys.path.insert(0,str(CORE))
from biopack import process
from biopack.common import read_json,write_json,sha256,require

CODE=r'''
from pathlib import Path
import anndata as ad,numpy as np,json,hashlib
from scipy import sparse
out=Path('/outputs')
def checksum(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
records={}
for name in ['recent','historical']:
    obj=ad.read_h5ad('/inputs/'+name+'.h5ad')
    if name=='recent':
        keep=obj.obs['treatment'].isin(['Scramble','R6-Mo']).to_numpy()
        assert keep.sum()==16
        explanation='All cultures from both treated arms; control and untreated SMA arms excluded by declared biological comparison, not downsampling. Same study, not an independent dataset.'
    else:
        donors=sorted(obj.obs['donor_id'].astype(str).unique())
        assert len(donors)==4
        donor=donors[-1];keep=(obj.obs['donor_id'].astype(str)==donor).to_numpy()
        assert keep.sum()==1303
        explanation='All deposited cells of complete fourth donor '+donor+'; all input genes retained. Same study and not an independent validation study.'
    subset=obj[keep,:].copy();counts=subset.layers['counts']
    values=counts.data if sparse.issparse(counts) else np.asarray(counts).ravel()
    assert np.isfinite(values).all() and (values>=0).all() and (values==np.floor(values)).all()
    expected=obj.layers['counts'][keep,:]
    assert (counts!=expected).nnz==0 if sparse.issparse(counts) else np.array_equal(counts,expected)
    assert list(subset.var_names)==list(obj.var_names) and list(subset.obs_names)==list(obj.obs_names[keep])
    path=out/(name+'.h5ad');subset.write_h5ad(path,compression='gzip')
    records[name]=dict(path=path.name,sha256=checksum(path),input_shape=list(obj.shape),output_shape=list(subset.shape),
                       source_sha256=checksum('/inputs/'+name+'.h5ad'),selection=explanation,
                       genes_removed=0,counts_transformed=False,source_identity_order='exact retained order')
(out/'preparation.json').write_text(json.dumps(records,indent=2)+'\n')
'''


def main():
    data=Path('D:/BioPack/gpb-capability-study-20261130');out=data/'paper-compatibility-inputs-01';out.mkdir(exist_ok=False)
    evidence=ROOT/'artifacts/gpb-capability-execution-20261130/paper-compatibility-inputs-01';evidence.mkdir(exist_ok=False)
    script=evidence/'prepare.py';script.write_text(CODE,encoding='utf8')
    sources={'recent':data/'recent-bulk-input-01/counts.h5ad','historical':data/'historical-baron-input-01/counts.h5ad'}
    record=dict(status='running',started_utc=datetime.now(timezone.utc).isoformat(),reason='Additional real, complete biological cohorts to test reusable input boundaries; primary full-deposition tests unchanged',source_files={str(p):sha256(p) for p in sources.values()},script_sha256=sha256(script))
    write_json(evidence/'report.json',record);start=time.monotonic()
    cmd=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--cpus','1','--memory','4g','--pids-limit','128','--tmpfs','/tmp:rw,size=128m','-e','HOME=/tmp','-e','OMP_NUM_THREADS=1','--mount',f'type=bind,source={script},target=/prepare.py,readonly','--mount',f'type=bind,source={out},target=/outputs']
    for name,p in sources.items():cmd+=['--mount',f'type=bind,source={p},target=/inputs/{name}.h5ad,readonly']
    cmd+=['--entrypoint','python','sha256:f68669fa91ffc462159e4aa4a4dbc6fe20dfb1259b663407eb9bac50a565713d','/prepare.py']
    with (evidence/'execution.log').open('wb') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=600)
    record.update(status='passed' if r.returncode==0 else 'failed',returncode=r.returncode,elapsed_seconds=time.monotonic()-start)
    if r.returncode==0:record['preparation']=read_json(out/'preparation.json')
    write_json(evidence/'report.json',record);print(record['status'])


if __name__=='__main__':main()

"""Documented rpy2 conversion-name compatibility, without algorithm changes."""
from pathlib import Path
import os,sys,json,time
ROOT=Path(__file__).resolve().parents[1];CORE=ROOT/'.development/gpb-0.8.4rc11'
sys.path.insert(0,str(CORE));os.environ['BIOPACK_ROOT']=str(CORE)
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.packaging.native_python import probe


def main():
    out=ROOT/'artifacts/gpb-capability-execution-20261130/historical-environment-07';out.mkdir(exist_ok=False);ctx=out/'context';ctx.mkdir()
    review=read_json(out.parent/'historical-environment-06/report.json');parent=review['image_id']
    patch='''from pathlib import Path
import hashlib,json
import scanpy_scripts.lib._utils as source
from rpy2.robjects import numpy2ri, r
import numpy as np
p=Path(source.__file__)
before=p.read_text()
old='numpy2ri.rpy2py(hm_embed)'; new='hm_embed if isinstance(hm_embed, np.ndarray) else numpy2ri.rpy2py(hm_embed)'
assert before.count(old)==1 and not hasattr(numpy2ri,'ri2py') and hasattr(numpy2ri,'rpy2py')
after=before.replace(old,new)
expected=np.array([[1.,3.,5.],[2.,4.,6.]])
actual=numpy2ri.rpy2py(r('matrix(as.numeric(1:6),nrow=2)'))
np.testing.assert_array_equal(actual,expected)
converted=actual if isinstance(actual,np.ndarray) else numpy2ri.rpy2py(actual)
np.testing.assert_array_equal(converted,expected)
p.write_text(after)
Path('/opt/paper2020-compatibility.json').write_text(json.dumps(dict(category='API_compatibility',path=str(p),old=old,new=new,before_sha256=hashlib.sha256(before.encode()).hexdigest(),after_sha256=hashlib.sha256(after.encode()).hexdigest(),conversion_check='Exact numeric2x3R-to-numpy shape/order/value comparison passed',algorithm_change=False),indent=2))
'''
    (ctx/'patch_conversion.py').write_text(patch)
    df='''FROM biopack/paper2020-compat-base:fixed
USER root
COPY patch_conversion.py /opt/patch_conversion.py
RUN /opt/paper2020/bin/python /opt/patch_conversion.py
USER 65532:65532
''';(ctx/'Dockerfile').write_text(df)
    report=dict(status='running',parent_image_id=parent,scope='Environment API compatibility only; full scientific reference not_run',repair='Preserve failed historical-native-01. rpy2 activation already converts Harmony output to ndarray; retain that array unchanged, otherwise use rpy2py. Test both R matrix conversion and ndarray identity, no formula or model change.',patch_script_sha256=sha256(ctx/'patch_conversion.py'),developer_intervention=True)
    write_json(out/'report.json',report);start=time.monotonic()
    try:
        with process.runtime_session():
            process.run(['docker','tag',parent,'biopack/paper2020-compat-base:fixed'],check=True,timeout=45)
            with (out/'build.log').open('wb') as log:r=process.run(['docker','build','--pull=false','-t','biopack/paper2020-native:qualification07',str(ctx)],stdout=log,stderr=process.STDOUT,timeout=300)
            require(r.returncode==0,'E_BUILD','Historical API compatibility build failed')
            image=json.loads(process.check_output(['docker','image','inspect','biopack/paper2020-native:qualification07'],text=True,timeout=45))[0]
            inventory=probe(image['Id'],'/opt/paper2020/bin/python');write_json(out/'native-python-inventory.json',inventory)
            receipt=json.loads(process.check_output(['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--entrypoint','cat',image['Id'],'/opt/paper2020-compatibility.json'],text=True,timeout=45));write_json(out/'compatibility-patch.json',receipt)
        report.update(status='passed_environment_only',image_id=image['Id'],image_size_bytes=image['Size'],inventory_sha256=sha256(out/'native-python-inventory.json'),patch_receipt_sha256=sha256(out/'compatibility-patch.json'))
    except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_BUILD'),error=str(exc))
    report['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',report);print(report['status'])


if __name__=='__main__':main()

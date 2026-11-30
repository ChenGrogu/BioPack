"""Verify the installed wheel's resources from a temporary working directory."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import uuid

site=Path(sys.argv[1]).resolve()
report_path=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(site))
os.environ.pop('BIOPACK_ROOT',None)
import biopack
from biopack.common import ROOT,catalog
from biopack.advisor.knowledge import metadata
from biopack.web.app import create_app
from fastapi.testclient import TestClient

assert Path(biopack.__file__).resolve().is_relative_to(site)
assert ROOT.is_relative_to(site) and len(catalog())==81
assert biopack.__version__=='0.4.0' and metadata()['method_count']==464
with tempfile.TemporaryDirectory(prefix='biopack-advisor-wheel-') as temp:
    previous=Path.cwd();os.chdir(temp)
    try:
        os.environ['BIOPACK_TOOL_REGISTRY']=str(Path(temp)/'empty-registry.json')
        app=create_app(Path(temp)/'state',token='wheel-probe-token',start_worker=False)
        with TestClient(app,headers={'Authorization':'Bearer wheel-probe-token'}) as c:
            assert '方法顾问' in c.get('/').text
            assert c.get('/advisor.js').status_code==200 and c.get('/advisor.css').status_code==200
            assert c.get('/api/advisor/catalog').json()['method_count']==464
            key=c.post('/api/advisor/conversations',json={'title':'Wheel probe'}).json()['id']
            response=c.post(f'/api/advisor/conversations/{key}/messages',json={'message':'scATAC fragments，想做区域计数和峰识别，只有CPU','mode':'local','request_id':uuid.uuid4().hex})
            assert response.status_code==202
            start=time.monotonic()
            while time.monotonic()-start<30:
                result=c.get('/api/advisor/conversations/'+key).json()['turns'][-1]
                if result['status'] not in ('queued','running'):break
                time.sleep(.1)
            assert result['status']=='completed' and result['result']['recommendations']
    finally:os.chdir(previous)
report={'status':'passed','package_version':biopack.__version__,'imported_package':str(Path(biopack.__file__).resolve()),'resource_root':str(ROOT),'method_count':metadata()['method_count'],'contract_count':len(catalog()),'checks':['installed wheel import','bundled literature JSON','standard contract resources','web HTML/CSS/JS','local scATAC consultation with candidates'],'scope':'Installed wheel in separate target; existing dependency environment reused; no fresh OS/dependency installation claim'}
report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(json.dumps(report,ensure_ascii=False))

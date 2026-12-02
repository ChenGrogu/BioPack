"""Control-plane PDF/context regressions; fixtures are not scientific validation."""
import copy
import json
import time
from pathlib import Path
import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from biopack.common import BioPackError, read_json, sha256
from biopack.workbench.context import project_context, select_passages
from biopack.workbench.papers import extract
from test_workbench import wb, invoke


def pdf_bytes():
    import io
    writer=PdfWriter()
    for text in ['Example method Luna reconstructs tissue', 'Code availability https://github.com/example/luna']:
        page=writer.add_blank_page(width=600,height=800)
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):font})})
        stream=DecodedStreamObject();stream.set_data(f'BT /F1 12 Tf 30 700 Td ({text}) Tj ET'.encode())
        page[NameObject('/Contents')]=writer._add_object(stream)
    out=io.BytesIO();writer.write(out);return out.getvalue()


def test_projection_retains_identity_errors_requirements_without_replaying_manifests():
    raw={'records':[{'id':'a'*32,'version':2,'epistemic':'user_requirement','body':{'text':'CPU offline'}}],
         'calls':[{'id':'b'*32,'tool':'method_search','result':{'literature_candidates':[
             {'method_name':'Luna','code_url':'https://github.com/example/luna','latest_version':'1.2',
              'dependencies':{'raw_source':'x'*460000}}]}},
             {'id':'c'*32,'status':'failed','result':{'error':{'code':'E_MODEL_BUDGET','message':'historic failure'}}}]}
    frozen=copy.deepcopy(raw);view=project_context(raw)
    assert raw==frozen and len(json.dumps(view))<4000
    assert view['records']==raw['records']
    assert view['calls'][1]==raw['calls'][1]
    candidate=view['calls'][0]['result']['literature_candidates'][0]
    assert candidate['latest_version']=='1.2' and candidate['code_url'].endswith('/luna')
    assert candidate['dependencies']['omitted_evidence']['sha256']


def test_pdf_text_receipt_pages_and_changed_bytes_rejected(tmp_path):
    path=tmp_path/'source.pdf';path.write_bytes(pdf_bytes());checksum=sha256(path)
    document=extract(path,checksum,tmp_path/'cache')
    assert document['status']=='text_extracted' and 'tissue' in document['pages'][0]['text']
    evidence=select_passages(document,'Luna')
    assert 'https://github.com/example/luna' in evidence['pages'][1]['text']
    assert select_passages(document,pages=[2])['omitted_pages']==[1]
    with pytest.raises(BioPackError,match='outside'):select_passages(document,pages=[0])
    # Even a warm cache may not hide replacement of the source file.
    path.write_bytes(b'changed')
    with pytest.raises(BioPackError,match='changed'):extract(path,checksum,tmp_path/'cache')


def test_image_only_pdf_is_not_claimed_read(tmp_path):
    writer=PdfWriter();writer.add_blank_page(width=10,height=10)
    path=tmp_path/'scanned.pdf';writer.write(path)
    assert extract(path,sha256(path),tmp_path/'cache')['status']=='needs_ocr'


def test_planning_reads_staged_pdf_and_preserves_original_snapshot(wb,monkeypatch):
    client,app,p,s=wb
    upload=client.post(f'/api/projects/{p}/uploads',files={'file':('method.pdf',pdf_bytes())}).json()
    material=client.post(f'/api/projects/{p}/materials',json={'kind':'paper','title':'method','upload_id':upload['id']}).json()
    source={'id':material['id'],'version':1}
    call=invoke(client,p,s,'agent_plan',{'message':'Use Luna','refs':[source]}).json()
    for _ in range(200):
        job=app.state.store.get(call['job_id'])
        if job['status']!='preparing':break
        time.sleep(.02)
    assert job['status']=='queued',job
    folder=app.state.store.root/'jobs'/job['id'];original=sha256(folder/'context.json')
    from biopack.workbench import planner
    seen=[]
    def ask(self,purpose,payload,schema):
        seen.append(payload)
        return {'answer':'Page 1 describes Luna; no execution verified','suggestions':[]}
    monkeypatch.setattr(planner.Model,'ask',ask)
    result=planner.plan(folder)
    assert result['status']=='passed' and sha256(folder/'context.json')==original
    paper=seen[0]['context']['paper_evidence'][0]
    assert paper.get('source_sha256')==upload['sha256'],paper
    assert paper['record_ref']==source
    assert 'tissue' in paper['pages'][0]['text']
    assert str(folder) not in json.dumps(seen[0])
    assert len(app.state.store.list())==1 # no suggested build or implicit source task
    assert read_json(folder/'context-projection.json')['paper_sources']==1
    read=invoke(client,p,s,'paper_read',{'source_ref':source,'pages':[2]},'read-page-002').json()
    assert read['status']=='passed' and read['result']['pages'][0]['page']==2
    other=client.post('/api/projects',json={'title':'other'}).json()['id']
    session=client.post(f'/api/projects/{other}/sessions',json={'title':'private'}).json()['id']
    assert invoke(client,other,session,'paper_read',{'source_ref':source}).status_code==404


def test_plan_retry_has_new_job_and_original_error(wb):
    client,app,p,s=wb
    original,_=app.state.workbench.records.reserve(p,s,'original-failure','agent_plan',{'message':'Luna','refs':[]},True)
    app.state.store.update(original['job_id'],'failed',{'error':{'code':'E_MODEL_BUDGET','message':'original'}})
    retry=invoke(client,p,s,'agent_plan',{'message':'Luna','refs':[],'previous_job_id':original['job_id']},'new-attempt').json()
    assert retry['job_id']!=original['job_id']
    assert app.state.store.get(original['job_id'])['summary']['error']['message']=='original'

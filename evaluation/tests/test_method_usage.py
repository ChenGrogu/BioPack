import copy
import json
import time
import pytest
from biopack.common import BioPackError, write_json
from biopack.method_usage import commands, method_packages, retrieve
from biopack.web.method_usage import MethodUsage, UsageQuestion
from biopack.web.store import Store


def method():
    return {'image_id':'sha256:'+'a'*64,'tool':{'tool_id':'scanpy-example','package':'biopack',
            'original_entrypoint':'scanpy.pp.calculate_qc_metrics','source':{}},
            'software_inventory':{'python_executable':'/opt/scanpy/bin/python','python_packages':{'scanpy':'1.11.2'},
                                  'r_packages':{'tools':'4.5.0','grid':'4.5.0'}},
            'artifacts':{'sif':{'status':'passed'}}}


def answer():
    return {'status':'ready','title':'QC','explanation':'Calculate QC','requirements':[],
            'citations':['doc1'],'language':'python','script':'print("output stays inside the container")',
            'argv':[],'dependencies':[{'name':'scanpy','version':'1.11.2','ecosystem':'python'}]}


def test_measured_python_environment_not_generic_python():
    rendered=commands(method(),answer(),[{'id':'doc1'}])
    assert '--entrypoint /opt/scanpy/bin/python' in rendered['docker']
    assert '/opt/scanpy/bin/python /scripts/analysis.py' in rendered['singularity']
    assert rendered['execution']=='not_run'
    assert '--network none' in rendered['docker'] and '--cleanenv' in rendered['singularity']


def test_missing_dependency_and_wrong_version_rejected():
    a=answer();a['dependencies'][0]['version']='9.9.9'
    with pytest.raises(BioPackError,match='another version'):
        commands(method(),a,[{'id':'doc1'}])


def test_invented_citation_rejected():
    with pytest.raises(BioPackError,match='cite'):
        commands(method(),answer(),[{'id':'different'}])


def test_missing_data_never_gets_executable_commands():
    a=answer();a['status']='needs_input'
    assert commands(method(),a,[]) is None


def test_native_cli_arguments_shell_quoted():
    a=answer();a.update(language='cli',argv=['analysis-cli','$(touch /host)','a;rm -rf /'],script='')
    result=commands(method(),a,[{'id':'doc1','entrypoint':'analysis-cli','executable':'/opt/env/bin/analysis-cli'}])
    assert "'$(touch /host)'" in result['docker'] and "'a;rm -rf /'" in result['docker']
    a['argv'][0]='bash'
    with pytest.raises(BioPackError,match='entrypoint'):
        commands(method(),a,[{'id':'doc1'}])


def test_package_identity_does_not_substring_match_dependencies():
    b=method();b['tool']['tool_id']='squidpy_grid_label_enrichment'
    b['tool']['original_entrypoint']='squidpy.gr.spatial_neighbors'
    b['software_inventory']['python_packages']={'squidpy':'1.6.5','rich':'15.0.0'}
    assert method_packages(b,'https://github.com/scverse/squidpy')=={'python':{'squidpy':'1.6.5'},'r':{},'system':{}}


def test_old_bundle_explicit_environment_is_resolved_by_probe():
    b=method();b['software_inventory']={};b['tool']['original_package']={'name':'scvi-tools','version':'1.4.2'}
    assert method_packages(b,'tool:multivi')['python']=={'scvi-tools':'1.4.2'}


def test_r_original_package_without_inventory_uses_r_documentation():
    b=method();b['software_inventory']={}
    b['tool']['original_package']={'name':'edgeR','version':'4.4.2'}
    b['tool']['original_entrypoint']='edgeR::glmQLFit'
    assert method_packages(b,'tool:edger')['r']=={'edgeR':'4.4.2'}


def test_document_search_selects_relevant_topic():
    docs={'records':[{'entrypoint':'qc','text':'calculate total counts and detected genes'},
                     {'entrypoint':'paga','text':'graph abstraction trajectory connectivity'}]}
    assert retrieve(docs,'graph abstraction trajectory',1)[0]['entrypoint']=='paga'


def test_persistence_idempotency_and_image_scope(tmp_path,monkeypatch):
    from biopack.web import method_usage as module
    bundle=tmp_path/'bundle.json';write_json(bundle,method())
    monkeypatch.setattr(module.method_library,'select',lambda store,key:{'identity':'scanpy','capabilities':[{'entry_id':'a'*24}]})
    monkeypatch.setattr(module.library,'select',lambda *a,**k:{'_bundle_path':str(bundle)})
    class Settings:
        def snapshot(self):return {'model':{'provider':'unit-test'}}
    class FakeModel:
        calls=[]
        def __init__(self,*a,**k):pass
        def ask(self,purpose,payload,schema):
            self.calls.append(purpose)
            return {'query':'qc'} if purpose=='usage_search' else answer()
    doc={'packages':{'python':{'scanpy':'1.11.2'},'r':{},'system':{}},
         'records':[{'id':'doc1','package':'scanpy','version':'1.11.2','entrypoint':'qc','location':'source','text':'calculate qc'}],
         'source':'test fixture, not scientific evidence','software_inventory':method()['software_inventory']}
    store=Store(tmp_path/'state');service=MethodUsage(store,Settings(),FakeModel,lambda *a:copy.deepcopy(doc))
    payload=UsageQuestion(request_id='b'*32,entry_id='a'*24,question='Calculate QC')
    first=service.submit('m',payload)
    deadline=time.monotonic()+5
    while service.get(first['id'])['status'] in ('queued','running') and time.monotonic()<deadline:time.sleep(.01)
    final=service.get(first['id']);assert final['status']=='completed',final
    assert service.submit('m',payload)['id']==first['id'] and len(FakeModel.calls)==2
    with pytest.raises(BioPackError,match='different input'):
        service.submit('m',payload.model_copy(update={'question':'Another question'}))
    with pytest.raises(BioPackError,match='another method'):
        service.submit('m',payload.model_copy(update={'request_id':'c'*32,'entry_id':'d'*24}))
    service.close();resumed=MethodUsage(store,Settings(),FakeModel,lambda *a:doc)
    assert resumed.get(first['id'])['status']=='completed' and len(FakeModel.calls)==2
    resumed.close()


def test_restart_marks_unfinished_request_without_repeating_model_call(tmp_path):
    store=Store(tmp_path/'state')
    first=MethodUsage(store,None);first.close()
    payload={'request_id':'a'*32,'entry_id':'b'*24,'question':'Use counts layer','locale':'en'}
    with store.connect() as db:
        db.execute('INSERT INTO method_usage_answers VALUES (?,?,?,?,?,?,?,?)',
                   ('c'*32,'a'*32,'method',0,0,'running',json.dumps(payload),'{}'))
    def unexpected_model(*args,**kwargs):
        pytest.fail('Restart must not repeat model or analysis execution')
    resumed=MethodUsage(store,None,unexpected_model)
    assert resumed.get('c'*32)['status']=='interrupted'
    assert resumed.get('c'*32)['payload']==payload
    resumed.close()

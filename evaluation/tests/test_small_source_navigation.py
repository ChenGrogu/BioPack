from biopack.common import sha256, BioPackError
from biopack.packaging.planner import select_evidence
import pytest


def test_small_repository_still_selects_actual_entrypoint(tmp_path):
    (tmp_path/'README.md').write_text('A method with an external public API.')
    api=tmp_path/'model.py'
    api.write_text('# introductory material\n'*4000+'def extract_embs(data):\n    return original(data)\n')
    source=dict(status='resolved',kind='repository',source_id='small',source_dir=str(tmp_path),
                evidence_selection='initial_heuristic',
                evidence=[{'file':'README.md','text':(tmp_path/'README.md').read_text()}],
                files=[{'path':p.name,'sha256':sha256(p),'size':p.stat().st_size} for p in tmp_path.iterdir()])
    class Model:
        calls=0
        def ask(self,purpose,payload,schema):
            self.calls+=1
            assert purpose=='select_files' and len(payload['file_index'])==2
            return {'files':['model.py'],'reason':'Inspect actual extract_embs definition'}
    model=Model();select_evidence(model,{'sources':[source]},'extract_embs cell representation')
    assert model.calls==1
    assert any('def extract_embs(data)' in item['text'] for item in source['evidence'])
    assert source['evidence_selection']=='model_selected_from_pinned_index'


def test_small_repository_rejects_invented_paths(tmp_path):
    class Model:
        def ask(self,*a):return {'files':['../../controller.py'],'reason':'Invalid fixture'}
    source={'status':'resolved','kind':'repository','source_id':'small','files':[{'path':'api.py'}],'evidence':[]}
    with pytest.raises(BioPackError):select_evidence(Model(),{'sources':[source]},'run')

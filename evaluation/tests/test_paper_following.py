from pathlib import Path
import pytest
from biopack.common import write_json, sha256
from biopack.packaging import sources as module
from biopack.packaging.diagnostics import diagnose
from biopack.packaging.planner import validate_discovery
from biopack.common import BioPackError


def test_primary_code_links_are_distinguished_from_cited_tools():
    record={'source_id':'paper','pages':[{'page':2,'text':'Our method is available at https://github.com/team/Method.\nReferences\nGENIE3 Author (2010) https://github.com/aertslab/GENIE3'},{'page':8,'text':'Code availability\nSoftware is available online at https://github.com/team/Method .'}]}
    candidates=module.paper_repository_candidates(record)
    assert len(candidates)==2
    method=next(c for c in candidates if c['url'].endswith('/Method'))
    other=next(c for c in candidates if c['url'].endswith('/GENIE3'))
    assert method['primary_link_evidence'] and not other['primary_link_evidence']
    assert [e['page'] for e in method['evidence']]==[2,8]


@pytest.mark.parametrize('follow,explicit',[(True,False),(False,False),(True,True)])
def test_source_following_is_bounded_deduplicated_and_recorded(tmp_path,monkeypatch,follow,explicit):
    pdf=tmp_path/'paper.pdf';pdf.write_bytes(b'%PDF-1.4')
    monkeypatch.setattr(module,'extract_pdf',lambda path:{'pages':[{'page':1,'text':'Method package This paper https://github.com/team/Method'}],'links':[],'extraction':'test','needs_ocr':False})
    calls=[]
    def checkout(url,revision,folder):
        calls.append(url);folder.mkdir();(folder/'NAMESPACE').write_text('export(infer)');(folder/'method.R').write_text('infer <- function(x) x');(folder/'data').mkdir();(folder/'data/refs.rda').write_bytes(b'opaque serialized fixture, never loaded')
        return 'a'*40
    monkeypatch.setattr(module,'archive_checkout',checkout)
    import yaml
    manifest={'sources':[{'id':'paper','path':'paper.pdf','kind':'pdf'}],'follow_paper_repositories':follow}
    if explicit: manifest['sources'].append({'id':'explicit','url':'https://github.com/team/Method.git','kind':'repository','transport':'archive','revision':'v1'})
    path=tmp_path/'sources.yaml';path.write_text(yaml.safe_dump(manifest))
    report,_=module.resolve_sources(path,tmp_path/'resolved')
    expected=1 if follow or explicit else 0
    assert len(calls)==expected
    if expected:
        repo=next(s for s in report['sources'] if s['kind']=='repository')
        assert repo['status']=='resolved' and repo['commit']=='a'*40
        assert 'NAMESPACE' in [f['path'] for f in repo['files']]
        assert repo['bundled_resource_inventory'][0]['included_in_code_snapshot'] is False
        assert not (Path(repo['source_dir'])/'data/refs.rda').exists()
    assert report['repository_discovery'][0]['status']==('already_supplied' if explicit else 'resolved' if follow else 'not_followed')


def test_diagnostics_does_not_confuse_code_contract_and_asset_gaps():
    caps=[{'capability_id':'step','name':'Network decoding','entrypoint':'pkg::decode','status':'needs_contract_extension','rationale':'Module-level statistics missing from edge contract'}]
    report=diagnose({'capabilities':caps},{'sources':[{'source_id':'code','kind':'repository','status':'resolved'}]})
    assert [b['kind'] for b in report['blockers']]==['needs_contract_extension']
    paper=diagnose({'capabilities':[]},{'sources':[{'source_id':'paper','kind':'pdf','status':'resolved'}]})
    assert paper['blockers'][0]['kind']=='source_resolution'


def test_no_matching_capability_does_not_probe_docker(tmp_path,monkeypatch):
    from biopack.packaging import controller
    class Model:
        def __init__(self,*a): self.usage={'calls':[],'cost':None}
    source={'sources':[{'source_id':'code','kind':'repository','status':'resolved'}]}
    cap={'capability_id':'step','status':'needs_contract_extension','name':'Module network','rationale':'Requires new common profile','entrypoint':'pkg::decode'}
    monkeypatch.setattr(controller,'Model',Model)
    monkeypatch.setattr(controller,'resolve_sources',lambda *a:(source,{}))
    monkeypatch.setattr(controller,'select_evidence',lambda *a:source)
    monkeypatch.setattr(controller,'discover',lambda *a:{'capabilities':[cap]})
    monkeypatch.setattr(controller.subprocess,'check_output',lambda *a,**kw:pytest.fail('No Docker call is justified without a matched capability'))
    manifest=tmp_path/'sources.yaml';manifest.write_text('sources: []')
    result=controller.package(manifest,tmp_path/'out')
    assert result['status']=='blocked'
    assert (tmp_path/'out/diagnostics.json').is_file()
    assert (tmp_path/'out/task_proposals/step.json').is_file()


@pytest.mark.parametrize('legacy',[True,False])
def test_capability_links_do_not_masquerade_as_source_relationships(legacy):
    evidence={'source_id':'code','file':'method.R','quote':'step_b uses step_a','supports':'dependency'}
    sources={'sources':[{'source_id':'code','status':'resolved','evidence':[{'file':'method.R','text':'step_b uses step_a'}]}]}
    caps=[{'capability_id':n,'source_ids':['code'],'status':'needs_contract_extension','evidence':[evidence]} for n in ('step_a','step_b')]
    edge={'from':'step_b','to':'step_a','relation':'uses' if legacy else 'depends_on','evidence':[evidence]}
    raw={'capabilities':caps,'relationships':[edge] if legacy else [],'workflow_links':[] if legacy else [edge]}
    out=validate_discovery(raw,sources,{'device':'cpu'})
    assert out['relationships']==[]
    assert out['workflow_links'][0]['data_compatibility']=='not_validated'
    assert out['workflow_links'][0]['relation']=='depends_on'
    if legacy: assert out['normalizations'][0]['original']==edge
    edge['to']='invented_step'
    with pytest.raises(BioPackError): validate_discovery(raw,sources,{'device':'cpu'})
    edge['to']='step_a';evidence['quote']='invented evidence'
    with pytest.raises(BioPackError,match='quote'): validate_discovery(raw,sources,{'device':'cpu'})


def test_empty_capabilities_are_not_ready():
    out=diagnose({'capabilities':[]},{'sources':[{'source_id':'code','kind':'repository','status':'resolved'}]})
    assert out['status']=='blocked'
    assert out['blockers'][0]['kind']=='unknown_task'

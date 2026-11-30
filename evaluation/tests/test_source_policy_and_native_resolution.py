import copy
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
import yaml
from biopack.common import BioPackError
from biopack.packaging import sources, native_python
from biopack.packaging.controller import effective_target


@pytest.mark.parametrize('url',[
    'https://git.bioconductor.org/packages/edgeR',
    'https://git.bioconductor.org/packages/edgeR.git',
    'https://github.com/owner/project.git'])
def test_known_repository_roots(url):
    assert sources.repository_host(url) in ('git.bioconductor.org','github.com')


@pytest.mark.parametrize('url',[
    'https://git.bioconductor.org.evil/packages/edgeR',
    'https://user@github.com/owner/project',
    'https://git.bioconductor.org/packages/../edgeR',
    'https://github.com/../project',
    'https://git.bioconductor.org/packages/edgeR?command=x',
    'http://git.bioconductor.org/packages/edgeR',
    'https://github.com/owner/project/tree/main',
    'https://git.bioconductor.org:443/packages/edgeR',
    'https://git.bioconductor.org/packages/%2e%2e'])
def test_repository_rejects_ambiguous_or_unsafe_roots(url):
    with pytest.raises(BioPackError):sources.repository_host(url)


def test_bioconductor_git_failure_never_uses_github_fallback(tmp_path,monkeypatch):
    url='https://git.bioconductor.org/packages/edgeR'
    manifest=tmp_path/'sources.yaml';manifest.write_text(yaml.safe_dump({'sources':[{'id':'edger','url':url}]}))
    def fail(*args):raise sources.subprocess.CalledProcessError(128,['git','fetch'])
    monkeypatch.setattr(sources,'git_checkout',fail)
    monkeypatch.setattr(sources,'archive_checkout',lambda *a:pytest.fail('Wrong hosting service fallback'))
    report,_=sources.resolve_sources(manifest,tmp_path/'out')
    assert report['sources'][0]['status']=='failed'
    assert report['sources'][0]['kind']=='repository'


@pytest.mark.parametrize('reachable',[True,False])
def test_historical_git_fallback_is_bounded_and_never_changes_commit(tmp_path,monkeypatch,reachable):
    commands=[];revision='a'*40
    def run(cmd,**kwargs):
        commands.append(cmd)
        if 'fetch' in cmd and cmd[-1]==revision:raise sources.subprocess.CalledProcessError(128,cmd)
        return SimpleNamespace(returncode=0 if 'cat-file' not in cmd or reachable else 128)
    monkeypatch.setattr(sources.subprocess,'run',run)
    monkeypatch.setattr(sources.subprocess,'check_output',lambda *a,**kw:revision+'\n')
    args=('https://git.bioconductor.org/packages/edgeR',revision,tmp_path/'repo',tmp_path/'log.txt')
    if reachable:
        assert sources.git_checkout(*args)==revision
        assert commands[-1][-2:]==['--detach',revision]
    else:
        with pytest.raises(BioPackError,match='bounded'):sources.git_checkout(*args)
        assert not any('checkout' in c for c in commands)
    assert sum('fetch' in c for c in commands)<=3


def knowledge_fixture(tmp_path,monkeypatch,settings=None,policy=None,follow=None):
    from biopack.packaging import knowledge
    pdf=tmp_path/'paper.pdf';pdf.write_bytes(b'unit fixture, not an analysis input')
    config={'sources':[{'id':'paper','kind':'pdf','path':str(pdf)}]}
    if settings is not None:config['method_knowledge']=settings
    if follow is not None:config['follow_paper_repositories']=follow
    manifest=tmp_path/'sources.yaml';manifest.write_text(yaml.safe_dump(config))
    monkeypatch.setattr(sources,'extract_pdf',lambda p:{'pages':[{'page':1,'text':'Method evidence'}]})
    linked={'paper_source_id':'paper','methods':[{'repository_status':'release_resolved','resolved':{'repository':'https://github.com/owner/tool','commit':'a'*40}}]}
    calls=[]
    def link(*a):calls.append(True);return copy.deepcopy(linked)
    monkeypatch.setattr(knowledge,'link_paper',link)
    monkeypatch.setattr(sources,'archive_checkout',lambda *a:pytest.fail('Following disabled'))
    result,_=sources.resolve_sources(manifest,tmp_path/'out',policy=policy)
    return result,calls


@pytest.mark.parametrize('settings,policy,follow',[
    ({'follow_repositories':False},None,None),
    ({'enabled':True},None,False),
    (None,{'method_knowledge':{'follow_repositories':False}},None)])
def test_follow_off_keeps_evidence_without_downloading_new_repositories(tmp_path,monkeypatch,settings,policy,follow):
    report,calls=knowledge_fixture(tmp_path,monkeypatch,settings,policy,follow)
    assert len(calls)==1 and len(report['sources'])==1
    assert report['sources'][0]['status']=='resolved'
    assert report['sources'][0]['method_knowledge']['methods'][0]['repository_status']=='not_followed'


def test_controller_knowledge_off_reaches_resolver(tmp_path,monkeypatch):
    report,calls=knowledge_fixture(tmp_path,monkeypatch,{'enabled':True},{'method_knowledge':{'enabled':False},'api_key':'DO_NOT_COPY'})
    assert not calls and len(report['sources'])==1
    assert 'DO_NOT_COPY' not in json.dumps(report)


@pytest.mark.parametrize('explicit',['inherited','isolated'])
def test_explicit_environment_survives_knowledge_links(explicit):
    manifest={'target':{'python_environment':explicit,'os':'linux'}};before=copy.deepcopy(manifest)
    target=effective_target(manifest,{}, {'sources':[{'knowledge_match':{'method':'x'}}]})
    assert target['python_environment']==explicit and manifest==before


def test_inconsistent_environment_fails_instead_of_overriding():
    with pytest.raises(BioPackError,match='conflict'):
        effective_target({'target':{'python_environment':'inherited'}},{'python_environment':'isolated'},{'sources':[]})
    assert effective_target({}, {}, {'sources':[{'knowledge_match':{'method':'x'}}]})['python_environment']=='isolated'


def test_native_range_resolution_keeps_all_constraints_and_exact_measured_pins():
    inventory={'packages':{'numpy':'1.17.5','packaging':'20.9'}}
    cap={'environment':{'pip':['numpy>=1,<1.18','numpy==1.17.5','packaging']}}
    before=copy.deepcopy(cap)
    result=native_python.bind(cap,inventory)
    assert result['requirements']==['numpy==1.17.5','packaging==20.9']
    assert result['declared_requirements']==before['environment']['pip'] and cap==before


@pytest.mark.parametrize('requirements',[
    ['numpy>=2'],['numpy==1.17.5','numpy<1'],['missing'],
    ['numpy @ https://example.org/file.whl'],['numpy[extra]'],['numpy;python_version<"3"']])
def test_native_resolution_rejects_unsatisfied_or_unverifiable_requirements(requirements):
    with pytest.raises(BioPackError):native_python.bind({'environment':{'pip':requirements}},{'packages':{'numpy':'1.17.5'}})


def test_native_generated_build_requirements_still_require_exact_pins():
    binding=native_python.bind({'environment':{'pip':['numpy>=1']}},{'packages':{'numpy':'1.17.5'}})
    with pytest.raises(BioPackError):native_python.split_requirements(['numpy>=1'],binding)
    with pytest.raises(BioPackError):native_python.split_requirements(['numpy==1.18.0'],binding)

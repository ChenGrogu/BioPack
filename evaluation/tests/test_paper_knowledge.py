import copy
import json
import zipfile
from pathlib import Path
import pytest
from biopack.advisor.knowledge import knowledge
from biopack.advisor.importer import load_rows
from biopack.common import BioPackError
from biopack.packaging.knowledge import mention_records,runtime_claims,resolve_release,enforce_versions
from biopack.packaging.dependencies import isolated_requirements,version_receipt_code,python_compatible

def paper(*pages):return {'source_id':'paper','kind':'pdf','pages':[{'page':i+1,'text':p} for i,p in enumerate(pages)]}
def scanpy(records):return next(m for m in records if m['method_name']=='Scanpy')

def test_use_version_and_reference_only_are_separate():
    records=mention_records(paper('Methods\nWe used Scanpy (version 1.9.1) for RNA counts.\nReferences\n1. Seurat: a software package.', '2. Using Scrublet (version 0.2.3).'))
    assert scanpy(records)['paper_versions']==['1.9.1']
    assert next(m for m in records if m['method_name']=='Scrublet')['role']=='reference_only'
    assert next(m for m in records if m['method_name']=='Seurat')['paper_versions']==[]

def test_current_release_never_becomes_unreported_paper_version():
    m=scanpy(mention_records(paper('We used Scanpy for scRNA analysis.')))
    assert m['latest_version'] and m['paper_versions']==[]
    assert m['version_alignment']=='not_verified'

def test_pdf_joined_citation_and_adjacent_runtime_versions():
    r=paper('We used Scanpy\n70 single-cell\nanalysis toolkit (v = 1.9.6, pandasv = 2.2.0, and numpyv = 1.26.3).\nWe used the Python version of Milo (v = 0.1.1). R and edgeR v4.0.2 were used.')
    assert scanpy(mention_records(r))['paper_versions']==['1.9.6']
    assert {(c['package'],c['version']) for c in runtime_claims(r)}=={('pandas','2.2.0'),('numpy','1.26.3')}

def test_common_words_and_nested_package_names_are_not_new_methods():
    records=mention_records(paper('We used the final stage of analysis, expression scale and portal. We used DESeq2 v1.40.0 and rmats2sashimiplot v2.0.4.'))
    assert all(m['role']!='used_in_analysis' for m in records if m['method_name'] in ('STAGE','SCALE','Portal'))
    assert not any(m['method_name'] in ('DESeq','rMATS') for m in records)

def test_two_paper_versions_remain_ambiguous():
    m=scanpy(mention_records(paper('We used Scanpy v1.9.1 here.','Methods\nWe used Scanpy v1.9.6 in the second analysis.')))
    assert m['version_status']=='conflicting_paper_versions'
    with pytest.raises(BioPackError):resolve_release(m,Path('unused-not-created'))

def test_exact_tag_and_distribution_identity_are_verified(tmp_path):
    m=scanpy(mention_records(paper('We used Scanpy v1.9.1.')));urls=[]
    def fetch(url,path,limit):
        urls.append(url)
        if '/git/ref/tags/' in url:data={'object':{'type':'commit','sha':'a'*40}}
        elif '/pypi/' in url:data={'info':{'name':'scanpy','version':'1.9.1','project_urls':{'Source':'https://github.com/theislab/scanpy'}},'urls':[]}
        else:data={'full_name':'scverse/scanpy'}
        Path(path).write_text(json.dumps(data),encoding='utf8')
    r=resolve_release(m,tmp_path,fetch)
    assert r['commit']=='a'*40 and r['installation']['requirements']==['scanpy==1.9.1']
    assert r['installation']['repository_identity_checks']
    assert all('HEAD' not in url and 'latest' not in url for url in urls)

def test_missing_historical_tag_does_not_fall_back_to_head(tmp_path):
    m=scanpy(mention_records(paper('We used Scanpy v1.9.1.')));urls=[]
    def missing(url,path,limit):urls.append(url);raise OSError('not found')
    with pytest.raises(BioPackError,match='refusing'):resolve_release(m,tmp_path,missing)
    assert len(urls)==2 and all('1.9.1' in url for url in urls)

def test_discovered_package_pin_must_equal_paper_pin():
    cap={'source_ids':['code'],'status':'matched','rationale':'example','environment':{'pip':['scanpy==1.11.2']}}
    source={'source_id':'code','commit':'a'*40,'knowledge_match':{'installation':{'status':'verified_release_metadata','distribution':'scanpy','version':'1.9.1'}}}
    rejected=enforce_versions(copy.deepcopy(cap),[source]);assert rejected['status']=='incompatible_profile'
    cap['environment']['pip']=['scanpy==1.9.1'];accepted=enforce_versions(cap,[source]);assert accepted['paper_version_alignment'][0]['status']=='aligned'

def test_paper_pins_override_isolated_protocol_defaults():
    req=isolated_requirements(['numpy==1.26.3','pandas==2.2.0','scanpy==1.9.6'])
    assert 'numpy==1.26.3' in req and 'numpy==1.26.4' not in req
    assert 'pandas==2.2.0' in req and 'pandas==2.2.3' not in req
    assert any(r.startswith('jsonschema==') for r in req)

def test_adjacent_runtime_and_supplied_revision_conflicts_are_rejected():
    cap={'source_ids':['code'],'status':'matched','rationale':'test','environment':{'pip':['scanpy==1.9.6','numpy==1.26.4']}}
    source={'source_id':'code','knowledge_match':{'installation':{'status':'verified_release_metadata','distribution':'scanpy','version':'1.9.6'},'runtime_version_claims':[{'package':'numpy','version':'1.26.3','quote':'numpyv = 1.26.3'}]}}
    assert enforce_versions(copy.deepcopy(cap),[source])['status']=='incompatible_profile'
    cap['environment']['pip']=['scanpy==1.9.6','numpy==1.26.3']
    assert enforce_versions(copy.deepcopy(cap),[source])['status']=='matched'
    source['paper_version_conflicts']=[{'status':'conflict','expected_commit':'a'*40,'actual_commit':'b'*40}]
    assert enforce_versions(cap,[source])['status']=='incompatible_profile'

def test_installed_version_receipt_rejects_unexpected_version():
    with pytest.raises(AssertionError):exec(version_receipt_code(['numpy==0.0.0']),{})

def test_python_constraints_and_annotations():
    assert python_compatible('3.11') and python_compatible('>=3.7,<3.12')
    assert not python_compatible('3.9') and not python_compatible('<3.10')
    with pytest.raises(BioPackError,match='system_notes'):python_compatible('3.11（协议环境）')

def test_resolved_pin_satisfies_range_but_cannot_replace_exact_paper_version():
    from biopack.packaging.generator import verify_generation
    generated={'adapter_python':'def run(request, loaded, output):\n    return {}, []\n','supporting_files':[],'pip_requirements':['scanpy==1.9.6','h5py==3.10.0'],'apt_packages':[],'install_commands':[],'notes':[],'algorithm_modified':False}
    capability={'environment':{'pip':['scanpy==1.9.6','h5py>=3']}}
    verify_generation(generated,capability)
    for requirements in (['scanpy==1.9.1','h5py==3.10.0'],['scanpy==1.9.6','h5py==2.10.0']):
        with pytest.raises(BioPackError):verify_generation({**generated,'pip_requirements':requirements},capability)

def test_restart_retains_and_checks_source_snapshots(tmp_path):
    import hashlib
    from biopack.common import write_json,sha256
    from biopack.packaging.restart import reuse_evidence
    from biopack.packaging.sources import snapshot_tree
    from biopack.interfaces.registry import active_config
    raw=tmp_path/'raw';raw.mkdir();(raw/'method.py').write_text('def run(x): return x\n')
    parent=tmp_path/'old';root=parent/'sources/code/source';root.mkdir(parents=True)
    files=snapshot_tree(raw,root);manifest=tmp_path/'source.yaml';manifest.write_text('sources: []')
    write_json(parent/'state.json',{'status':'failed','manifest_sha256':sha256(manifest),'frozen_contracts_sha256':'frozen'})
    write_json(parent/'interface-configuration.json',active_config())
    source={'source_id':'code','kind':'repository','status':'resolved','source_dir':str(root),'files':files,'snapshot_sha256':hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest(),'evidence':[{'file':'method.py','text':'def run(x): return x\n'}]}
    write_json(parent/'selected-sources.json',{'sources':[source]});write_json(parent/'classification.json',{'capabilities':[]})
    new=tmp_path/'new';new.mkdir();report,_=reuse_evidence(parent,manifest,new,'frozen')
    assert Path(report['sources'][0]['source_dir']).is_relative_to(new)
    assert (parent/'sources/code/source/method.py').exists() and (new/'source-evidence-reuse.json').exists()
    (root/'method.py').write_text('tampered')
    with pytest.raises(BioPackError,match='snapshot changed'):reuse_evidence(parent,manifest,tmp_path/'other','frozen')

def test_linux_entrypoint_is_written_as_lf_bytes(tmp_path):
    from biopack.packaging.generator import make_context
    cap={'capability_id':'test_qc','contract_id':'cell_qc/rna_counts@1.0.0','entrypoint':'scanpy.pp.calculate_qc_metrics','source_ids':[],'required_assets':[],'evidence':[]}
    generated={'adapter_python':'def run(request, loaded, output):\n    pass\n','supporting_files':[],'pip_requirements':['scanpy==1.9.1'],'apt_packages':[],'install_commands':[]}
    folder=tmp_path/'context';make_context(folder,cap,generated,{'sources':[]},'base:test',{'python_environment':'isolated'})
    assert b'\r' not in (folder/'biotool-isolated').read_bytes()
    docker=(folder/'Dockerfile').read_text();assert 'WORKDIR /opt/biopack-isolated' in docker and '"pip", "check"' in docker

def test_unsafe_knowledge_identifier_and_dca_homonym():
    corpus=copy.deepcopy(knowledge());corpus['methods']=[corpus['methods'][0]];corpus['methods'][0]['method_id']='../../escape'
    with pytest.raises(BioPackError,match='safe stable'):mention_records(paper('Methods'),corpus)
    records=mention_records(paper('We used the R package for decision curve analysis (DCA).'))
    assert all(m['role']!='used_in_analysis' for m in records if m['method_name']=='DCA')

def test_discovery_repairs_invalid_evidence_without_weakening_validator(monkeypatch):
    from biopack.packaging import planner
    from biopack.interfaces import resolution
    class Model:
        config={'max_discovery_repairs':1}
        calls=[]
        def ask(self,purpose,payload,schema):
            self.calls.append((purpose,copy.deepcopy(payload)))
            return {'capabilities':[]}
    calls=[]
    def validate(result,sources,target):
        calls.append(1)
        if len(calls)==1:raise BioPackError('E_EVIDENCE','literal quote missing')
        return result
    monkeypatch.setattr(planner,'validate_discovery',validate)
    monkeypatch.setattr(resolution,'resolve_interfaces',lambda model,result,report:result)
    model=Model();planner.discover(model,{'sources':[]},'test',{'device':'cpu'})
    assert [x[0] for x in model.calls]==['discovery','discovery_repair']
    assert model.calls[1][1]['validation_failure']['code']=='E_EVIDENCE'

def test_workbook_join_preserves_links_versions_and_domains(tmp_path):
    def sheet(headers,values):
        def row(items,n):
            return '<row>'+''.join(f'<c r="{chr(65+i)}{n}" t="inlineStr"><is><t>{s}</t></is></c>' for i,s in enumerate(items))+'</row>'
        return '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'+row(headers,1)+row(values,2)+'</sheetData></worksheet>'
    path=tmp_path/'methods.xlsx'
    with zipfile.ZipFile(path,'w') as z:
        z.writestr('xl/worksheets/sheet1.xml',sheet(['方法ID','方法/系列','主类别','主要用途','组学标签','论文'],['M-test','Scanpy','分析平台与工作流','RNA分析','scRNA/snRNA','https://doi.org/test']))
        z.writestr('xl/worksheets/sheet2.xml',sheet(['方法ID','方法/系列','输入数据语义','别名','版本对应实现/组件','最新可查软件版本','GPU需求'],['M-test','Scanpy','RNA counts','SCANPY','scanpy','1.13.0','可选（CPU可运行）']))
    m=load_rows(path)[0]
    assert m['domains']==['scrna'] and m['gpu_requirement']=='optional'
    assert m['aliases']==['SCANPY'] and m['version_component']=='scanpy' and m['latest_version']=='1.13.0'

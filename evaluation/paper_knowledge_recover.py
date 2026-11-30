"""Explicit post-fault verification of unchanged generated images, not automatic success.

The original attempt and its failed tests remain untouched. This evaluation-only
recovery creates new receipts after a documented host runtime repair.
"""
import argparse,copy,json,shutil,subprocess
from pathlib import Path
from biopack.common import read_json,write_json,sha256,require,contract
from biopack.execution import run
from biopack.packaging.controller import convert_sif,test_requests,process
from biopack.packaging.delivery import prepare_delivery
from biopack.interfaces.registry import interface_scope


def recover(parent,output,manifest,config,capability,context_path=None):
    parent=Path(parent).resolve();folder=Path(output).resolve()
    require(not folder.exists(),'E_OUTPUT_EXISTS','Use a new recovery directory')
    state=read_json(parent/'state.json');classification=read_json(parent/'classification.json')
    cap=next(c for c in classification['capabilities'] if c['capability_id']==capability)
    import yaml
    cfg=yaml.safe_load(Path(config).read_text(encoding='utf8'))
    folder.mkdir(parents=True);method=folder/'methods'/capability;method.mkdir(parents=True)
    if context_path:
        context=Path(context_path).resolve()
        require(context.is_relative_to(parent/'methods'/capability),'E_PATH','Recovery context must belong to this capability')
        for f in read_json(context/'context-manifest.json')['files']:
            require(sha256(context/f['path'])==f['sha256'],'E_CHECKSUM','Original build context changed: '+f['path'])
        tag='biopack/recovered-'+capability+':'+sha256(context/'generated_adapter.py')[:12]
        build=process(['docker','build','--network','default','-t',tag,str(context)],method/'build.log',cfg.get('build_timeout_seconds',900))
        write_json(folder/'rebuild.json',{'manual_host_recovery':True,'context':str(context),'build':build,'tag':tag})
        require(build['returncode']==0,'E_BUILD','Unchanged context rebuild failed; see build.log')
        image=json.loads(subprocess.check_output(['docker','image','inspect',tag],text=True))[0]['Id']
        from biopack.packaging.dependencies import version_receipt_code,isolated_requirements
        reqs=isolated_requirements(read_json(context/'generated.json')['pip_requirements'])
        receipt=process(['docker','run','--rm','--network','none','--read-only','--entrypoint','python',image,'-c',version_receipt_code(reqs)],method/'installed-versions.json',60)
        require(receipt['returncode']==0,'E_PAPER_VERSION','Rebuilt environment pin mismatch')
        old={'context':str(context),'generated_sha256':sha256(context/'generated_adapter.py'),'image_id':image,'build':build,'installed_versions':read_json(method/'installed-versions.json')}
    else:
        old=next(a for a in reversed(state['capabilities'][capability]['attempts']) if a.get('build',{}).get('returncode')==0 and a.get('image_id'))
        context=parent/old['context']
    require(sha256(context/'generated_adapter.py')==old['generated_sha256'],'E_CHECKSUM','Generated adapter changed')
    image=old['image_id'];info=json.loads(subprocess.check_output(['docker','image','inspect',image],text=True))[0]
    require(info['Id']==image,'E_IMAGE','Immutable image identity changed')
    for name in ('selected-sources.json','classification.json','interface-configuration.json'):
        shutil.copyfile(parent/name,folder/name)
    shutil.copytree(parent/'methods'/capability/'assets',method/'assets')
    intervention={'kind':'explicit_runtime_recovery','parent':str(parent),'parent_state_sha256':sha256(parent/'state.json'),'original_attempt':old['context'],'reason':'Docker Desktop D-drive mount fault followed by storage exhaustion. See host-repair.json. Reuse immutable built image or explicitly rebuild unchanged verified context, without editing generated adapter.','unchanged_context_rebuilt':bool(context_path),'automatic_end_to_end_success':False}
    write_json(folder/'runtime-recovery.json',intervention)
    newstate={'version':'0.5.0','status':'running','agent_sha256':state['agent_sha256'],'frozen_contracts_sha256':state['frozen_contracts_sha256'],'human_interventions':[intervention],'capabilities':{},'parent':str(parent)}
    item={'classification':'matched','status':'not_run','automatic_generation':True,'attempts':[],'fidelity':'not_run'};newstate['capabilities'][capability]=item
    write_json(folder/'state.json',newstate)
    manifest=Path(manifest).resolve();source_manifest=yaml.safe_load(manifest.read_text(encoding='utf8'))
    interface=read_json(folder/'interface-configuration.json')
    with interface_scope(interface):
        spec=contract(cap['contract_id']);requests=test_requests(spec,source_manifest,manifest)
        tool=read_json(context/'tools/registry.json')['tools'][0];tool['image']=image
        result={'attempt':0,'kind':'host_repair_retest','context':str(context),'generated_sha256':old['generated_sha256'],'image_id':image,'installed_versions':old['installed_versions'],'tests':[],'build':{'status':'reused_existing_build','original':old['build']}}
        item['attempts'].append(result)
        for n,request in enumerate(requests):
            out=method/f'test-{n}';test=run(capability,request,out,'docker',image,tool_record=tool,asset_root=method/'assets')
            result['tests'].append({'request':str(request),'request_sha256':sha256(request),'status':test['status'],'errors':test.get('errors',[]),'output':out.relative_to(folder).as_posix()})
            write_json(folder/'state.json',newstate)
        passed=bool(requests) and all(t['status']=='passed' for t in result['tests']);item['status']=result['status']='passed' if passed else 'failed'
        if passed:
            receipt=convert_sif(image,method,cfg);tool['sif']='image.sif' if receipt['sif']['status']=='passed' else None
            bundle={'bundle_version':'1.0.0','tool':tool,'image_id':image,'image_tag':next(iter(info.get('RepoTags') or []),image),'contract_id':cap['contract_id'],'contract_lifecycle':spec['lifecycle'],'source_evidence':cap['evidence'],'assets':cap['required_assets'],'artifacts':receipt,'validation':{'interface_and_execution':'passed','request_count':len(requests),'request_hashes':[sha256(p) for p in requests],'scientific_fidelity':'not_run','docker':'passed','apptainer':'not_run','singularity':'not_run','data_kind':'real PBMC3k subsets; see data/provenance.json'},'generation':{'provider':'codex','model':'gpt-6-astra','adapter_sha256':old['generated_sha256'],'human_modifications':[],'human_interventions':[intervention],'original_generation':str(context/'generated.json')},'frozen_contracts_sha256':state['frozen_contracts_sha256'],'interface_configuration':interface,'interface_sha256':spec.get('interface_sha256'),'paper_version_alignment':cap.get('paper_version_alignment',[]),'installed_versions':old['installed_versions'],'method_knowledge':[s['knowledge_match'] for s in read_json(folder/'selected-sources.json')['sources'] if s.get('knowledge_match') and s['source_id'] in cap['source_ids']]}
            write_json(method/'bundle.json',bundle);prepare_delivery(method/'bundle.json');item['bundle']=(method/'bundle.json').relative_to(folder).as_posix();item['artifacts']=receipt;item['delivery_status']='passed' if receipt['sif']['status']=='passed' else 'blocked'
        newstate['status']=item['status'];newstate['delivery_status']=item.get('delivery_status','blocked');newstate['success_scope']='Explicit post-host-repair retest of an unchanged model-generated image; not a fresh automatic packaging success';write_json(folder/'state.json',newstate)
    print(json.dumps({'folder':str(folder),'status':newstate['status'],'delivery_status':newstate['delivery_status']}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('parent');p.add_argument('output');p.add_argument('manifest');p.add_argument('config');p.add_argument('capability');p.add_argument('--context');a=p.parse_args()
    try:recover(a.parent,a.output,a.manifest,a.config,a.capability,a.context)
    except Exception as exc:
        path=Path(a.output)/'recovery-error.json';write_json(path,{'status':'failed','error':{'code':getattr(exc,'code','E_RECOVERY'),'message':str(exc)},'manual_host_recovery':True});raise

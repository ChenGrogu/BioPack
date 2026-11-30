"""Reconcile interrupted receipt writing, checking actual files and test outputs.

No missing analysis test is promoted; native SIF execution remains not_run until
the separate verifier runs. The interrupted state is preserved verbatim.
"""
import json,subprocess,tarfile,shutil,sys
from pathlib import Path
from biopack.common import read_json,write_json,sha256,require,contract
from biopack.validation import validate_inputs,validate_output
from biopack.packaging.delivery import prepare_delivery
from biopack.interfaces.registry import interface_scope

def finalize(folder):
    folder=Path(folder).resolve();state=read_json(folder/'state.json')
    if not (folder/'state.before-finalization.json').exists():shutil.copyfile(folder/'state.json',folder/'state.before-finalization.json')
    interface=read_json(folder/'interface-configuration.json')
    with interface_scope(interface):
        for key,item in state['capabilities'].items():
            step=item['attempts'][-1];image=step['image_id'];context=Path(step['context']);method=folder/'methods'/key
            cap=next(c for c in read_json(folder/'classification.json')['capabilities'] if c['capability_id']==key)
            spec=contract(cap['contract_id']);tests=step['tests']
            require(len(tests)==2 and all(t['status']=='passed' for t in tests),'E_TEST','Two successful Docker analyses required')
            for test in tests:
                request=Path(test['request']);req=read_json(request);out=folder/test['output'];result=read_json(out/'result.json')
                require(sha256(request)==test['request_sha256'] and result['status']=='passed' and result['image_id']==image,'E_CHECKSUM','Test evidence changed')
                _,loaded=validate_inputs(req,request.parent);validate_output(req,loaded,result['outputs']['core'],out)
            archive=method/'image.docker.tar';sif=method/'image.sif'
            with tarfile.open(archive) as tar:
                index=json.load(tar.extractfile('index.json'))
                require(image in [m['digest'] for m in index['manifests']],'E_IMAGE','Archive immutable image identity mismatch')
            command=['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--user','65532:65532','--mount',f'type=bind,source={sif},target=/image.sif,readonly','biopack/sif-builder:1.5.5','sif','list','/image.sif']
            try:p=subprocess.run(command,capture_output=True,text=True,timeout=60)
            except subprocess.TimeoutExpired:
                write_json(method/'sif-structure-timeout.json',{'status':'failed','timeout_seconds':60,'command':command,'stage':'structure_check','analysis_test':False});raise
            (method/'sif-structure-check.log').write_text(p.stdout+p.stderr,encoding='utf8')
            require(p.returncode==0,'E_SIF','Native SIF structure check failed')
            receipt={'docker_archive':{'path':archive.name,'sha256':sha256(archive),'size_bytes':archive.stat().st_size},'sif':{'status':'passed','path':sif.name,'sha256':sha256(sif),'size_bytes':sif.stat().st_size,'converter':'biopack/sif-builder:1.5.5','elapsed_seconds':None,'execution':{'apptainer':'not_run','singularity':'not_run'},'receipt_recovery':'Interrupted receipt write; archive identity, native SIF structure and existing Docker result contents independently rechecked'}}
            require(sha256(context/'generated_adapter.py')==step['generated_sha256'],'E_CHECKSUM','Generated adapter changed')
            tool=read_json(context/'tools/registry.json')['tools'][0];tool.update(image=image,sif='image.sif')
            info=json.loads(subprocess.check_output(['docker','image','inspect',image],text=True))[0]
            intervention={'kind':'receipt_finalization_after_interruption','original_state':'state.before-finalization.json','algorithm_edits':False,'fresh_automatic_success':False}
            state['human_interventions'].append(intervention)
            bundle={'bundle_version':'1.0.0','tool':tool,'image_id':image,'image_tag':next(iter(info.get('RepoTags') or []),image),'contract_id':cap['contract_id'],'contract_lifecycle':spec['lifecycle'],'source_evidence':cap['evidence'],'assets':cap['required_assets'],'artifacts':receipt,'validation':{'interface_and_execution':'passed','request_count':2,'request_hashes':[t['request_sha256'] for t in tests],'scientific_fidelity':'not_run','docker':'passed','apptainer':'not_run','singularity':'not_run','data_kind':'real PBMC3k subsets; see data/provenance.json'},'generation':{'provider':'codex','model':'gpt-6-astra','adapter_sha256':step['generated_sha256'],'human_modifications':[],'human_interventions':state['human_interventions'],'original_generation':str(context/'generated.json')},'frozen_contracts_sha256':state['frozen_contracts_sha256'],'interface_configuration':interface,'interface_sha256':spec.get('interface_sha256'),'paper_version_alignment':cap.get('paper_version_alignment',[]),'installed_versions':step['installed_versions'],'method_knowledge':[s['knowledge_match'] for s in read_json(folder/'selected-sources.json')['sources'] if s.get('knowledge_match') and s['source_id'] in cap['source_ids']]}
            write_json(method/'bundle.json',bundle);prepare_delivery(method/'bundle.json')
            step['status']='passed';item.update(status='passed',bundle=(method/'bundle.json').relative_to(folder).as_posix(),artifacts=receipt,delivery_status='passed')
        state.update(status='passed',delivery_status='passed',success_scope='Existing Docker analyses and artifacts rechecked after interrupted receipt write; remaining scientific/runtime checks tracked separately')
        write_json(folder/'state.json',state)
    print(json.dumps({'folder':str(folder),'status':'passed'}))

if __name__=='__main__':finalize(sys.argv[1])

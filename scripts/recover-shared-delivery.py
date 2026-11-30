"""Export an already-tested shared image after a host failure, without regeneration.

Creates a separate recovery record. Original attempts and their failed delivery
status stay untouched. Supports early 0.8 jobs without a delivery checkpoint.
"""
import argparse
import copy
import json
from pathlib import Path
import shutil
import yaml
from biopack import process
from biopack.common import read_json,write_json,sha256,require
from biopack.packaging.controller import frozen_hash
from biopack.packaging.shared import deliver_checkpoint
from biopack.packaging.environments import probe


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--job',required=True)
    parser.add_argument('--output',required=True);parser.add_argument('--config',required=True)
    args=parser.parse_args();job=Path(args.job).resolve();out=Path(args.output).resolve()
    require(not out.exists(),'E_OUTPUT_EXISTS','Recovery output must be new')
    old=read_json(job/'state.json');require(frozen_hash()==old['frozen_contracts_sha256'],'E_FROZEN','Input/output definitions changed')
    classification=read_json(job/'classification.json')
    selected=[c for c in classification['capabilities'] if old['capabilities'].get(c['capability_id'],{}).get('attempts',[]) and old['capabilities'][c['capability_id']]['attempts'][-1].get('status')=='passed']
    require(selected,'E_DELIVERY','No validated image to recover')
    groups={old['capabilities'][c['capability_id']]['shared_image_group'] for c in selected}
    require(len(groups)==1,'E_DELIVERY','Select a job containing one complete shared image group')
    group_id=next(iter(groups));records=[old['capabilities'][c['capability_id']]['attempts'][-1] for c in selected]
    require(len({r['image_id'] for r in records})==1,'E_IMAGE','Validated uses have different images')
    image_id=records[0]['image_id'];context=Path(records[0]['context'])
    for item in read_json(context/'context-manifest.json')['files']:
        path=(context/item['path']).resolve()
        require(path.is_relative_to(context) and sha256(path)==item['sha256'],'E_CHECKSUM','Build context changed: '+item['path'])
    for record in records:
        require(record['tests'] and all(t['status']=='passed' and sha256(t['request'])==t['request_sha256'] for t in record['tests']),
                'E_CHECKSUM','Accepted test requests changed or did not pass')
    cfg=yaml.safe_load(Path(args.config).read_text(encoding='utf-8'));cfg['register']=False
    tools={t['tool_id']:t for t in read_json(context/'tools/registry.json')['tools']}
    require(set(tools)=={c['capability_id'] for c in selected},'E_DELIVERY','Every use in the shared image must have passed')
    out.mkdir(parents=True);state=copy.deepcopy(old);state['status']='running'
    state['source_job_agent_sha256']=state.pop('agent_sha256',None)
    state['human_interventions'].append({'kind':'developer_delivery_recovery','source_job':str(job),
        'source_state_sha256':sha256(job/'state.json'),'script_sha256':sha256(__file__),
        'scope':'No model calls, adapter changes or rebuild; export immutable image whose analyses already passed. Not a fully automatic packaging success.'})
    write_json(out/'state.json',state)
    with process.runtime_session():
        try:
            inventory=probe(image_id);drafts={}
            for cap in selected:
                key=cap['capability_id'];method=out/'methods'/key;method.mkdir(parents=True)
                source=job/'methods'/key
                for filename in ('interface.json','execution-plan.json','input-preflight.json'):
                    shutil.copyfile(source/filename,method/filename)
                if (source/'assets').exists():shutil.copytree(source/'assets',method/'assets')
                tool=copy.deepcopy(tools[key]);tool['image']=image_id
                spec=read_json(method/'interface.json');record=old['capabilities'][key]['attempts'][-1]
                genfile=context/('generation_'+key+'.json');gen=read_json(genfile)
                module=tool['adapter'].split(':')[0]
                drafts[key]={'bundle_version':'1.0.0','tool':tool,'image_id':image_id,'image_tag':None,
                    'contract_id':cap['contract_id'],'contract_lifecycle':spec['lifecycle'],
                    'assets':cap['required_assets'],'source_evidence':cap['evidence'],
                    'validation':{'interface_and_execution':'passed','request_count':len(record['tests']),
                        'request_hashes':[t['request_sha256'] for t in record['tests']],
                        'scientific_fidelity':'not_run','docker':'passed','singularity':'not_run','apptainer':'not_run',
                        'input_preflight':'passed','data_kind':'see_request_provenance'},
                    'generation':{'provider':cfg.get('model',{}).get('provider'),'model':cfg.get('model',{}).get('model'),
                        'adapter_sha256':sha256(context/(module+'.py')),'human_modifications':[],
                        'compatibility_notes':gen.get('notes',[]),'algorithm_modified':gen['algorithm_modified']},
                    'frozen_contracts_sha256':old['frozen_contracts_sha256'],
                    'interface_configuration':read_json(job/'interface-configuration.json'),
                    'execution_plan':cap['execution_plan'],'installed_versions':read_json(context.parent/'installed-versions.json'),
                    'software_inventory':inventory,'paper_version_alignment':cap.get('paper_version_alignment',[]),
                    'build_target':{'os':'linux','architecture':'amd64','device':'cpu','offline':True},
                    'delivery_recovery':state['human_interventions'][-1]}
            group=out/'shared-images'/group_id;group.mkdir(parents=True)
            checkpoint=group/'delivery-checkpoint.json'
            write_json(checkpoint,{'version':'1.0.0','group_id':group_id,'image_id':image_id,'build_attempts':records[0]['attempt']+1,'bundles':drafts})
            state['shared_delivery_checkpoints']={group_id:{'path':checkpoint.relative_to(out).as_posix(),'sha256':sha256(checkpoint)}}
            write_json(out/'state.json',state);deliver_checkpoint(group_id,out,state,cfg)
            state.update(status='passed',runtime_blocked=None)
        except Exception as exc:
            state.update(status='blocked',recovery_error={'code':getattr(exc,'code','E_DELIVERY'),'message':str(exc)})
        write_json(out/'state.json',state)
    print(json.dumps({'status':state['status'],'state':str(out/'state.json'),'error':state.get('recovery_error')}))
    return int(state['status']!='passed')


if __name__=='__main__':raise SystemExit(main())

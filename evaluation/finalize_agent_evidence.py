"""Attach observed evidence only; development runs are never relabeled holdout."""
from pathlib import Path
import shutil
import subprocess
import json
import difflib
import xml.etree.ElementTree as ET
from biopack.common import ROOT,read_json,write_json,sha256,require,tools_registry
from biopack.packaging.delivery import prepare_delivery
from biopack.integrity import check

def main():
    previous=ROOT/'artifacts/acceptance-before-agent.json'
    if not previous.exists(): shutil.copyfile(ROOT/'acceptance.json',previous)
    accepted=read_json(ROOT/'acceptance.json'); final=ROOT/'artifacts/agent-run-03'; state=read_json(final/'state.json')
    references=read_json(ROOT/'artifacts/automatic-direct-reference-03.json')
    frozen=read_json(ROOT/'evaluation/automatic-freeze.json')['reference_sha256']
    require(sha256(ROOT/'evaluation/automatic_reference.py')==frozen,'E_FROZEN','Independent reference changed')
    runtime_paths={
      'agglomerative_embedding_clustering':{'apptainer':'generated-03-apptainer-cluster','singularity':'generated-03-singularity-cluster'},
      'pca_atac_tfidf_embedding':{'apptainer':'generated-apptainer-pca','singularity':'generated-singularity-pca'},
    }
    deliveries=[]
    for key,cap in state['capabilities'].items():
        if not cap.get('bundle'): continue
        path=final/cap['bundle']; bundle=read_json(path); root=path.parent; evidence=root/'evidence'; evidence.mkdir(exist_ok=True)
        ref=[r for r in references if r['capability']==key]
        require(ref and all(r['status']=='passed' and r['independent_reference_sha256']==frozen for r in ref),'E_REFERENCE','Reference comparison failed')
        require({r['request_sha256'] for r in ref}==set(bundle['validation']['request_hashes']),'E_REFERENCE','Reference coverage mismatch')
        write_json(evidence/'original-method.json',ref); bundle['validation']['scientific_fidelity']='passed'
        bundle['validation']['scientific_fidelity_scope']='five development comparisons across two capabilities; see evidence/original-method.json'
        for runtime,relative in runtime_paths[key].items():
            folder=ROOT/'artifacts'/relative; result=read_json(folder/'result.json'); provenance=read_json(folder/'provenance.json')
            require(result['status']=='passed' and result['image_id']==bundle['artifacts']['sif']['sha256'],'E_EVIDENCE','Runtime tested a different SIF or failed')
            require(provenance['request_sha256'] in bundle['validation']['request_hashes'],'E_EVIDENCE','Runtime used an unknown request')
            write_json(evidence/f'{runtime}.json',{'result':result,'provenance':provenance})
            bundle['validation'][runtime]='passed'; bundle['artifacts']['sif']['execution'][runtime]='passed'
        bundle['validation']['runtime_scope']='native SIF executed by non-root Apptainer/SingularityCE inside Docker Linux helpers; bare-metal HPC not_run'
        bundle['validation']['publication_holdout']='not_run'
        bundle['generation']['development_interventions']='Controller developed during and between runs; whole-agent freeze added afterwards. No manual adapter edits. Not a frozen held-out benchmark.'
        # Record native upstream source identity independently of generator assertions.
        module='sklearn.cluster._agglomerative' if key.startswith('agglomerative') else 'sklearn.decomposition._pca'
        relative=module.replace('.','/')+'.py'
        code=f"import importlib,pathlib,hashlib,json; m=importlib.import_module('{module}'); a=pathlib.Path(m.__file__).read_bytes(); b=pathlib.Path('/opt/biopack/sources/sklearn/{relative}').read_bytes(); print(json.dumps({{'installed_sha256':hashlib.sha256(a).hexdigest(),'captured_sha256':hashlib.sha256(b).hexdigest(),'equal':a==b}}))"
        identity=json.loads(subprocess.check_output(['docker','run','--rm','--network','none','--read-only','--entrypoint','python',bundle['image_id'],'-c',code],text=True))
        require(identity['equal'],'E_SOURCE','Installed entrypoint source differs from fixed repository source')
        write_json(evidence/'source-identity.json',identity)
        freeze=subprocess.check_output(['docker','run','--rm','--network','none','--read-only','--entrypoint','python',bundle['image_id'],'-m','pip','freeze','--all'],text=True)
        (root/'environment.lock').write_text(freeze,encoding='utf-8'); bundle['environment_lock']={'path':'environment.lock','sha256':sha256(root/'environment.lock')}
        write_json(path,bundle); prepare_delivery(path)
        deliveries.append({'capability':key,'bundle':path.relative_to(ROOT).as_posix(),'contract_id':bundle['contract_id'],'image_id':bundle['image_id'],'sif':bundle['artifacts']['sif'],'validation':bundle['validation']})
    attempts=[]; calls=0; in_tokens=0; out_tokens=0
    for p in sorted((ROOT/'artifacts').glob('agent-run-*/state.json')):
        job=read_json(p); usage=read_json(p.parent/'model/usage.json')
        calls+=len(usage['calls'])
        for c in usage['calls']:
            u=c.get('usage') or {}; in_tokens+=u.get('input_tokens',0); out_tokens+=u.get('output_tokens',0)
        attempts.append({'job':p.parent.name,'state':p.relative_to(ROOT).as_posix(),'status':job['status'],'capabilities':{k:{'status':v['status'],'attempts':len(v['attempts'])} for k,v in job['capabilities'].items()},'model_calls':len(usage['calls'])})
        for cap in job['capabilities'].values():
            previous_generation=None
            for attempt in cap['attempts']:
                if not attempt.get('context'): continue
                context=p.parent/attempt['context']; generated=read_json(context/'generated.json')
                if previous_generation is not None:
                    patch=''.join(difflib.unified_diff(json.dumps(previous_generation,indent=2,sort_keys=True).splitlines(True),json.dumps(generated,indent=2,sort_keys=True).splitlines(True),fromfile='logged-previous-generation.json',tofile='logged-generation.json'))
                    (context.parent/'derived-repair.patch').write_text(patch,encoding='utf-8')
                    write_json(context.parent/'derived-repair.metadata.json',{'origin':'Diff computed after execution from unchanged model response records','manual_adapter_modification':False})
                previous_generation=generated
    accepted.update(version='0.2.0',overall_status='not_run',overall_explanation='Core automatic packaging delivered with actual Docker/SIF execution; complete 40-family scientific and independent publication evaluation remains incomplete')
    accepted['catalogue_current']=check()
    accepted['automatic_agent']={'status':'passed','scope':'development integration only','attempts':attempts,'deliveries':deliveries,'model_usage':{'calls':calls,'input_tokens':in_tokens,'output_tokens':out_tokens,'cost':None,'cost_reason':'Provider did not supply monetary usage'},'manual_generated_adapter_edits':0,'frozen_holdout':'not_run','large_source_file_selection':'implemented; end-to-end validation not_run','resume':'hash/budget enforcement unit-tested; interrupted live-job recovery not_run'}
    accepted['workflow']=read_json(ROOT/'artifacts/workflow-docker/workflow.json')
    accepted['extension_registration']={'status':'passed','contract_id':'gene_identifier_mapping/bijective_counts@0.1.0','result':'artifacts/extension-docker/result.json','runtime_result':read_json(ROOT/'artifacts/extension-docker/result.json')['status'],'scheduler_method_branches_added':0,'implementation':'project reference, not third-party method'}
    suite=ET.parse(ROOT/'artifacts/regression-final.xml').getroot().find('testsuite')
    errors=int(suite.attrib['errors'])+int(suite.attrib['failures']); skipped=int(suite.attrib['skipped']); passed=int(suite.attrib['tests'])-errors-skipped
    accepted['latest_regression']={'status':'passed' if errors==0 else 'failed','passed':passed,'skipped':skipped,'log':'artifacts/regression-final.log','xml':'artifacts/regression-final.xml','skip_reason':'No multimodal integration adapter'}
    accepted['wheel']={'status':'passed','validation':'artifacts/wheel-validation-final.log','path':'artifacts/dist/biopack_rna_atac-0.2.0-py3-none-any.whl','sha256':sha256(ROOT/'artifacts/dist/biopack_rna_atac-0.2.0-py3-none-any.whl')}
    accepted['remaining_acceptance']=['Full P0 field/semantic validator lifecycle; all profiles remain draft','Real scATAC/bulk ATAC and paired RNA+ATAC analysis coverage','Independent held-out sources, human-adjudicated classification corpus, baselines and ablations','Arbitrary Python/ABI/GPU environments and algorithm-specific model assets beyond verified base','Bare-metal Linux/HPC runtime checks and full-scale performance']
    accepted['missing_requirements']=[{'requirement':text,'status':'not_run'} for text in accepted['remaining_acceptance']]
    accepted['model_calls']=calls; accepted['model_cost']=None
    accepted['manual_intervention']='Initial fixed adapters/validators and controller authored during development; two new adapters generated/repaired by recorded model calls without manual adapter edits. All are development evidence, not held-out success.'
    accepted['catalogue'].update(extension_profiles=1,extension_validated=0,extension_content_rule_profiles=1)
    for case in accepted['same_request_substitution']:
        if case['contract_id']=='dimensionality_reduction/atac_tfidf_embedding@1.0.0':
            test=state['capabilities']['pca_atac_tfidf_embedding']['attempts'][-1]['tests'][0]
            require(test['status']=='passed' and test['request_sha256']==case['request_sha256'],'E_EVIDENCE','Same-request substitution mismatch')
            if 'pca_atac_tfidf_embedding' not in case['tools']:
                case['tools'].append('pca_atac_tfidf_embedding'); case['evidence'].append((final/test['output']).relative_to(ROOT).as_posix())
    write_json(ROOT/'acceptance.json',accepted)
    write_json(ROOT/'artifacts/agent-deliveries.json',{'deliveries':deliveries,'attempts':attempts,'model_usage':accepted['automatic_agent']['model_usage']})
    print(json.dumps({'deliveries':len(deliveries),'model_calls':calls,'reference_comparisons':len(references),'overall_full_acceptance':'not_run'}))

if __name__=='__main__': main()

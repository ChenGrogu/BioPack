"""Isolate the tested rc3 controller and a separately named source-first harness."""
from pathlib import Path
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require


def main():
    base=ROOT/'artifacts/gpb-prospective-20261129'
    source=ROOT/'.development/gpb-0.8.4rc3'
    manifest=read_json(ROOT/'artifacts/gpb-core-completion-20261129/wheel-check-01/source-manifest.json')
    target=ROOT/'.development/gpb-prospective-084rc3';target.mkdir(exist_ok=False)
    for name,digest in manifest['files'].items():
        require(sha256(source/name)==digest,'E_FROZEN','Tested candidate source changed')
        dest=target/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source/name,dest)
    for name in ('prospective_interfaces_20261129.py',):
        shutil.copyfile(ROOT/'evaluation'/name,target/'evaluation'/name)
    worker=(ROOT/'evaluation/experiment_onboarding_recovery.py').read_text(encoding='utf8')
    a=worker.index('def generic_plan(');b=worker.index('\ndef generic_generate(',a)
    worker=worker[:a]+'''def generic_plan(model,report,case):
    from evaluation.prospective_interfaces_20261129 import generic_plan as select
    return select(model,report,case,generic_sources)

'''+worker[b:]
    old="""                caps=[c for c in classification['capabilities'] if c['status']=='matched' and c['contract_id']==case['contract_id']]
                require(len(caps)==1,'E_UNMATCHED','Expected exactly one compatible main workflow; other capabilities remain separate evidence')
                cap=caps[0]
"""
    new="""                from evaluation.prospective_interfaces_20261129 import prioritized_capability
                cap=prioritized_capability(classification)
            write_json(out/'selected-interface.json',{'selection':cap,'target_interface_was_supplied':False})
            require(cap['contract_id']==case['contract_id'],'E_INCOMPATIBLE','Selected interface differs from independently frozen expected interface')
"""
    require(old in worker,'E_SOURCE','Unexpected harness revision');worker=worker.replace(old,new)
    # This evaluates no-ID selection across the full catalogue, not the old hinted interface mode.
    old="    interface_config,job_root=case_settings(case,out.resolve())"
    new=old+"\n    require(interface_config=={'version':'1.0.0','mode':'defaults','contracts':[]},'E_EXPERIMENT','No preferred/hidden target interfaces allowed')"
    require(old in worker,'E_SOURCE','Missing settings guard');worker=worker.replace(old,new)
    worker=worker.replace('"""Post-study development replay with current controller; never primary heldout evidence."""',
        '"""New source-first prospective evaluation; independent of original heldout results."""')
    (target/'evaluation/experiment_onboarding_prospective.py').write_text(worker,encoding='utf8')
    supervisor=(ROOT/'evaluation/experiment_supervisor_recovery.py').read_text(encoding='utf8').replace('evaluation/experiment_onboarding_recovery.py','evaluation/experiment_onboarding_prospective.py')
    (target/'evaluation/experiment_supervisor_prospective.py').write_text(supervisor,encoding='utf8')
    changes=['evaluation/prospective_interfaces_20261129.py','evaluation/experiment_onboarding_prospective.py','evaluation/experiment_supervisor_prospective.py']
    # The scientific controller, schemas and native comparisons are not modified here.
    for name,digest in manifest['files'].items():
        require(sha256(target/name)==digest,'E_FROZEN','A copied tested file was changed')
    write_json(base/'controller-preparation-01.json',dict(status='prepared_isolated_prospective_harness',
        controller_root=str(target),controller_version='0.8.4rc3',source_manifest_sha256=sha256(ROOT/'artifacts/gpb-core-completion-20261129/wheel-check-01/source-manifest.json'),
        unchanged_tested_files=len(manifest['files']),new_evaluation_files={name:sha256(target/name) for name in changes},
        expected_interface_in_matching_prompt=False,production_changed=False,attempts_started=0))
    print(target)


if __name__=='__main__':main()

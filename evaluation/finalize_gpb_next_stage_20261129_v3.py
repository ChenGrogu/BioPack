"""Index actual next-stage evidence and ship public source/configuration artifacts."""
from pathlib import Path
import json
import re
import shutil
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require


def entry(path):
    path=Path(path);return dict(path=str(path),sha256=sha256(path),bytes=path.stat().st_size)


def main():
    base=ROOT/'artifacts/gpb-next-stage-20261129';out=base/'delivery-03';out.mkdir(exist_ok=False)
    recovery=read_json(base/'glmgampoi-dtype-recovery-03/report.json')
    arena=read_json(base/'glmgampoi-exact-arena-01/report.json')
    portable=read_json(base/'portable-check-01/report.json')
    wheel=read_json(base/'wheel-check-01/report.json');human=read_json(base/'human-packet-02/report.json')
    require(recovery['status']=='passed_development_recovery' and arena['status']=='passed_exact_request_extension','E_ACCEPTANCE','Incomplete actual analysis')
    require(portable['status']=='passed' and human['status']=='passed_public_handoff_checks','E_ACCEPTANCE','Incomplete delivery')
    require(wheel['status']=='passed_candidate_install_and_full_file_checks','E_ACCEPTANCE','Wheel check failed')
    require(read_json(base/'human-cli-final-03/report.json')['status']=='passed','E_CLI','Final public CLI failed')
    tests=(base/'candidate-pytest-02.log').read_text(encoding='utf8');require('788 passed, 2 skipped' in tests,'E_TEST','Candidate regression incomplete')
    require('8 passed' in (base/'human-support-tests.log').read_text(),'E_TEST','Public support checks incomplete')
    preflight=json.loads((base/'coordinator-frozen-judge-preflight-01.log').read_text(encoding='utf-8-sig'))
    require(preflight['status']=='passed_frozen_judge_preflight' and preflight['files']==1174,'E_FROZEN','Original judge not restored')
    source=ROOT/'.development/gpb-0.8.4rc4';manifest=read_json(base/'wheel-check-01/source-manifest.json')
    archive=out/'BioPack-0.8.4rc4-source.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for name,h in manifest['files'].items():
            require(sha256(source/name)==h,'E_FROZEN','Candidate source changed after verification')
            z.write(source/name,'BioPack-0.8.4rc4/'+name)
    with zipfile.ZipFile(archive) as z:
        for name,h in manifest['files'].items():
            require(__import__('hashlib').sha256(z.read('BioPack-0.8.4rc4/'+name)).hexdigest()==h,'E_CHECKSUM','Source ZIP differs')
    shutil.copyfile(wheel['wheel'],out/Path(wheel['wheel']).name)
    original=ROOT/'artifacts/formal-recovery-20261126/heldout-batch-plan-04/batch.json'
    require(sha256(original)=='b0013a5919f72100ccbd503a3326104f6ab74b1032b6b7cf8626088565bcff1e','E_FROZEN','Formal result changed')
    baseline=ROOT/'artifacts/gpb-prospective-20261129/batch-01/batch.json'
    require(sha256(baseline)=='ed7f8c42f158792f6b6aaa072a10cfafb9b603262b274e5547f48804088d0145','E_FROZEN','Prior prospective batch changed')
    acceptance=dict(status='completed_stage_with_external_work_pending',candidate_version='0.8.4rc4',production_version='0.8.3',production_deployed=False,
        catalogue=dict(initial_task_families=40,profiles=91,validated_profiles=0,status='draft'),
        candidate=dict(regression=dict(passed=788,skipped=2,log=entry(base/'candidate-pytest-02.log')),
            initial_development_check=dict(passed=784,failed=4,skipped=2,source='Observed pytest tool output; initial early runtime probing was corrected before final candidate freeze',
                failures=['invalid-input preflight ordering','exact capability reuse ordering','unmatched capability must not probe Docker','host-failure isolation fixture']),
            installed_file_checks=69,wheel=entry(out/Path(wheel['wheel']).name),source=entry(archive),source_files=len(manifest['files']),
            runtime_context=entry(base/'actual-base-context.json'),LLM_replay='not_run'),
        methods=[dict(method='glmGamPoi',version='1.18.0',commit='cadcedbc6fc82651f99448077858821b47295272',
            contract_id='differential_expression/bulk_design_counts@1.0.0',adaptation='passed_developer_repair',automatic_success=False,
            OCI='passed',SIF='passed',docker='passed',singularity_ce_docker_helper='passed',apptainer='not_run',direct_host_sif='not_run',
            independent_original_comparison='passed',unique_real_inputs=2,recovery_cells=4,exact_arena_cells=4,additional_standalone_runs=1,
            repeated_inputs_not_independent_datasets=True,original_failure_preserved=True,bundle=entry(recovery['bundle']),
            evidence=[entry(base/'glmgampoi-dtype-recovery-03/report.json'),entry(base/'glmgampoi-exact-arena-01/report.json'),entry(base/'portable-check-01/report.json')])],
        human=dict(status='not_run',operator_machine='Separate clean Linux machine/VM',prior_exposure='Results only; no adapter or repair code, user-declared',
            cases=['limma_voom','scpred','macs3'],packet=human['directory'],checksums=entry(Path(human['directory'])/'checksums.json'),
            files=human['files'],bytes=human['bytes'],support_unit_tests=8,target_adapter_supplied=False,original_source_supplied=True,
            actual_operator_timings=None,actual_success_rate=None,cost=None,external_clean_linux='not_run',coordinator_frozen_files_verified=1174),
        prior_experiments=dict(formal=entry(original),formal_outcomes={'passed':4,'failed':5,'prerequisite_blocked':3},
            prospective=entry(baseline),prospective_outcomes={'passed':1,'failed':3},changed=False),
        failures=[entry(base/f'glmgampoi-dtype-recovery-{i:02d}/report.json') for i in (1,2)],
        model_calls_this_stage=0,monetary_model_cost=None,remaining=['Real human attempts','Independent source review','Candidate LLM development replay','Direct target-host SIF/HPC validation if claimed'])
    write_json(base/'acceptance.json',acceptance)
    docs=['docs/gpb-next-stage-20261129.md','docs/human-linux-step-by-step.md','docs/human-baseline.md','docs/operator-handoff.md']
    scripts=['evaluation/'+n for n in ('human_linux_workbench.py','human_external_judge_relocated.py','prepare_human_linux_packet_20261129.py',
        'finalize_human_linux_packet_20261129.py','prepare_human_frozen_judge_20261129.py','run_human_frozen_judge.py',
        'run_glmgampoi_dtype_recovery_20261129.py','run_glmgampoi_dtype_recovery_20261129_v2.py','run_glmgampoi_dtype_recovery_20261129_v3.py',
        'verify_gpb_candidate_084rc4.py','verify_next_stage_delivery_20261129.py','extend_bulk_arena_glmgampoi_20261129.py',
        'tests/test_human_linux_handoff.py','finalize_gpb_next_stage_20261129.py','finalize_gpb_next_stage_20261129_v2.py','finalize_gpb_next_stage_20261129_v3.py')]
    receipts=[base/'acceptance.json',base/'catalog-check.log',base/'candidate-pytest-02.log',base/'human-support-tests.log',
        base/'candidate-preparation.json',base/'actual-base-context.json',base/'coordinator-frozen-judge-preflight-01.log',
        base/'wheel-check-01/report.json',base/'wheel-check-01/source-manifest.json',base/'wheel-check-01/installed-check.json',
        base/'human-packet-01/report.json',base/'human-packet-02/report.json',base/'human-cli-final-03/report.json',
        base/'portable-check-01/report.json',base/'glmgampoi-exact-arena-01/report.json']
    receipts += [base/f'glmgampoi-dtype-recovery-{i:02d}/report.json' for i in (1,2,3)]
    public_paths=[ROOT/n for n in docs+scripts]+receipts
    supplement=out/'BioPack-next-stage-20261129-supplement.zip'
    with zipfile.ZipFile(supplement,'w',zipfile.ZIP_DEFLATED) as z:
        for p in public_paths:z.write(p,'BioPack-0.8.4rc4/'+p.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(supplement) as z:
        for p in public_paths:require(__import__('hashlib').sha256(z.read('BioPack-0.8.4rc4/'+p.relative_to(ROOT).as_posix())).hexdigest()==sha256(p),'E_CHECKSUM','Supplement differs')
    index=dict(status='passed_public_source_and_wheel_delivery',files=[entry(archive),entry(out/Path(wheel['wheel']).name),entry(supplement)],
        source_files_verified=len(manifest['files']),supplement_files_verified=len(public_paths),
        human_packet=human['directory'],method_bundle=recovery['bundle'],acceptance=entry(base/'acceptance.json'),
        private_evaluator_in_public_supplement=False,production_deployed=False,
        operator_instruction='Read only the human packet/handbook before the human baseline; engineering source may reveal other-arm implementations.')
    write_json(out/'index.json',index)
    write_json(out/'checksums.json',{p.name:sha256(p) for p in out.iterdir() if p.is_file() and p.name!='checksums.json'})
    print(index['status'],len(manifest['files']),len(public_paths))


if __name__=='__main__':main()

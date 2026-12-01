"""Link actual evidence for the accepted GPB plan; never manufacture acceptance."""
from datetime import datetime, timezone
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files


def main():
    base = ROOT / 'artifacts/gpb-implementation-20261129'
    target = base / 'implementation-status-01.json'
    require(not target.exists(), 'E_OUTPUT_EXISTS', 'Do not overwrite the implementation checkpoint')
    screen = base / 'source-screen-01'
    review = dict(status='eligibility_review_incomplete', automatic_attempts_started=0,
        formal_selection_frozen=False, source_report_sha256=sha256(screen / 'report.json'),
        independent_review='pending_real_reviewer', candidates=[
            dict(method='scClassify', version='1.5.1', commit='74fe32784b401492da0fd203736f39bcd6f2a2c5',
                 candidate_interface='cell_annotation/reference_transfer@2.0.0',
                 matching_status='incompatible_profile', formal_selection='not_selected',
                 reason='Native output can retain an intermediate hierarchy label outside supplied reference labels. It is not equivalent to native abstention.',
                 evidence=[dict(file='scClassify/R/predict_scClassify.R', lines=[593,604],
                           sha256=sha256(screen/'scClassify/R/predict_scClassify.R')),
                           dict(file='scClassify/R/ensemble.R', lines=[58,100],
                           sha256=sha256(screen/'scClassify/R/ensemble.R'))],
                 next_check='Seek an independently defined faithful hierarchy mode; do not relabel intermediate predictions or weaken the current interface.',
                 native_execution='not_run', adapter_authored=False),
            dict(method='glmGamPoi', version='1.18.0', commit='cadcedbc6fc82651f99448077858821b47295272',
                 candidate_interface='differential_expression/bulk_design_counts@1.0.0',
                 matching_status='conditional_source_match_not_validated', formal_selection='not_frozen',
                 entrypoints=['glmGamPoi::glm_gp', 'glmGamPoi::test_de'],
                 evidence=[dict(file='glmGamPoi/R/test_de.R', lines=[135,168,252,263,324],
                           sha256=sha256(screen/'glmGamPoi/R/test_de.R'))],
                 version_policy='Fixed Bioconductor RELEASE_3_20 revision for R 4.4 compatibility; not a claim about publication-original or latest version.',
                 unresolved=['Verify native max_lfc=Inf preserves unclipped log2 effect under the chosen public mode.',
                             'Verify source/version dependencies and legitimate design/contrast input boundaries.',
                             'Complete real-input native feasibility and independent reference without supplying an adapter to the generator.'],
                 native_execution='not_run', adapter_authored=False)])
    write_json(screen / 'eligibility-review-01.json', review)
    files = [base/'core-audit-02/report.json', base/'reuse-gate-01/report.json',
        base/'core-evidence-index-01/report.json', base/'candidate-084rc2/wheel-check-01/report.json',
        base/'candidate-084rc2/wheel-check-01/installed-check.json', base/'candidate-084rc2/regression-01.xml',
        base/'candidate-084rc2/full-sif-replay-01/plan.json', base/'candidate-084rc2/full-sif-replay-01/report.json',
        base/'storage-stop-02/report.json', screen/'report.json', screen/'eligibility-review-01.json',
        ROOT/'docs/gpb-implementation-20261129.md', ROOT/'docs/gpb-application-note-plan-20261129.md',
        ROOT/'artifacts/next-round-20261129/sif-workspace-probe-07/report.json',
        ROOT/'artifacts/next-round-20261129/sif-workspace-probe-08/report.json',
        Path('D:/BioPack/pycistopic-development-20261129-02/report.json')]
    frozen = ROOT/'artifacts/pycistopic-development-20261129/selection-02/lock.json'
    lock = read_json(frozen); verify_files(lock['files'])
    primary = ROOT/'artifacts/formal-recovery-20261126/heldout-batch-plan-04/batch.json'
    require(sha256(primary)=='b0013a5919f72100ccbd503a3326104f6ab74b1032b6b7cf8626088565bcff1e',
            'E_FROZEN','Primary comparison changed')
    tests = ET.parse(base/'candidate-084rc2/regression-01.xml').getroot()
    suites = [tests] if tests.tag=='testsuite' else list(tests)
    totals = {k:sum(int(s.attrib.get(k,0)) for s in suites) for k in ('tests','failures','errors','skipped')}
    totals['passed'] = totals['tests']-totals['failures']-totals['errors']-totals['skipped']
    installed = read_json(base/'candidate-084rc2/wheel-check-01/installed-check.json')
    replay = read_json(base/'candidate-084rc2/full-sif-replay-01/report.json')
    require(replay['status'] not in ('running','prepared'), 'E_ACTIVE_JOB', 'Wait for actual SIF replay terminal state')
    result = dict(status='first_implementation_round_recorded_not_project_complete',
        created_utc=datetime.now(timezone.utc).isoformat(), accepted_plan=True,
        candidate_version='0.8.4rc2', production_controller_changed=False, candidate_deployed=False,
        profiles_validated=0, profiles_draft=91, regression=totals,
        independent_wheel_checks=dict(passed=installed['passed'], total=installed['total'], status=installed['status']),
        same_request_evidence_index=dict(retained_runtime_cells=48, checked_files=173, new_scientific_fits=0),
        new_diagnostic_cases=dict(total=12, frozen_expectations_met=5, candidate_expectations_met=12,
            newly_detected_false_acceptances=7, biological_replicates=False, developer_defined_posthoc=True),
        full_input_sif_candidate_replay=replay, environment_reuse_gate='passed_three_measured_version_cases',
        environment_conflict_build='not_run', cold_vs_reuse_timing='not_measured',
        source_only_automatic_comparison='not_frozen_not_run', human_controls='not_run_waiting_real_operators',
        independent_source_review='pending_real_reviewer', direct_linux_hpc='not_run',
        old_pycistopic_attempt='failed_with_manual_runtime_stop_after_confirmed_storage_failure',
        old_pycistopic_native_fit_completed='not_established', old_pycistopic_fidelity='not_run',
        frozen_files_unchanged=len(lock['files']), original_formal_result=dict(passed=4,failed=5,prerequisite_blocked=3),
        primary_batch_sha256=sha256(primary), new_model_evaluation_calls=0, new_native_reference_fits=0,
        monetary_cost=None, human_control_measurements=0,
        evidence={str(p):sha256(p) for p in files})
    write_json(target,result)
    print(result['status'], 'candidate SIF:', replay['status'])


if __name__ == '__main__':
    main()

"""Summarize terminal diagnostic evidence without promoting it to acceptance."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys
import xml.etree.ElementTree as ET
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from evaluation.archive_frozen_evaluation_sources import verify as verify_source_archive

BASE = ROOT / 'artifacts/training-recovery-20261127'
SHORT = BASE / 'multivi-epochs-02'
LONG = BASE / 'multivi-epochs-03'
PYCI = BASE / 'pycistopic-low-overhead-04'
COMPLETE = BASE / 'multivi-complete-01'


def continuation(folder):
    path = folder / 'report.json'
    if not path.exists(): return dict(status='not_run')
    report = read_json(path)
    require(report['status'] not in ('waiting_for_complete_multivi','running_serial_stages'),
            'E_UPSTREAM', 'Continuation queue is still active')
    protocol = read_json(folder / 'protocol.json')
    require(sha256(folder / 'protocol.json') == report['protocol_sha256'], 'E_CHECKSUM', 'Continuation protocol changed')
    verify_files(protocol['files'])
    for row in report['stages']:
        if row.get('report_sha256'):
            require(sha256(Path(row['output'])/'report.json') == row['report_sha256'], 'E_CHECKSUM', 'Continuation stage changed')
    return dict(status=report['status'], report=str(path), sha256=sha256(path),
                stages=report['stages'], code=report.get('code'), error=report.get('error'))


def seed_checks(folder):
    path=folder/'report.json'
    if not path.exists(): return dict(status='not_run',completed_adapter_analyses=0,completed_independent_reference_fits=0,passed_comparisons=0)
    report=read_json(path)
    require(report['status']!='running','E_UPSTREAM','Seed experiment is still running')
    lock=read_json(report['lock'])
    require(sha256(report['lock'])==report['lock_sha256'],'E_CHECKSUM','Seed lock changed')
    verify_files(lock['files'])
    require(len(report['runs'])==len(lock['requests'])==6,'E_EVIDENCE','Seed row count differs from selection')
    for row, selected in zip(report['runs'],lock['requests']):
        require(all(row[k]==selected[k] for k in ('dataset','seed','request_sha256')),'E_EVIDENCE','Seed row selection differs')
        if row.get('adapter_analysis_status')=='passed':
            root=Path(row['generated_output']); result=read_json(root/'result.json')
            require(result['status']=='passed' and sha256(root/'result.json')==row['generated_result_sha256'],
                    'E_EVIDENCE','Accepted seed output changed')
            for descriptor in result['outputs'].values():
                core=(root/descriptor['path']).resolve()
                require(core.is_relative_to(root.resolve()) and sha256(core)==descriptor['sha256'],'E_CHECKSUM','Seed core changed')
        native=row.get('native',{})
        if native.get('status')=='passed':
            root=Path(native['output'])
            require(sha256(root/'receipt.json')==native['receipt_sha256'] and read_json(root/'receipt.json')['status']=='passed'
                and sha256(root/'reference.tsv')==native['reference_sha256'],'E_EVIDENCE','Seed native evidence changed')
        if row['status']=='passed':
            require(row.get('adapter_analysis_status')==native.get('status')==row.get('comparison',{}).get('status')=='passed',
                    'E_EVIDENCE','Seed success requires both original and adapter results plus fidelity')
    counts=dict(completed_adapter_analyses=sum(r.get('adapter_analysis_status')=='passed' for r in report['runs']),
        completed_independent_reference_fits=sum(r.get('native',{}).get('status')=='passed' for r in report['runs']),
        passed_comparisons=sum(r.get('comparison',{}).get('status')=='passed' for r in report['runs']))
    require(all(report[k]==v for k,v in counts.items()),'E_EVIDENCE','Seed totals differ from completed rows')
    recovery = None
    if report.get('recovery_protocol_sha256'):
        from evaluation.recover_scpred_seed_mount import verify_recovery
        recovery = verify_recovery(folder)
        require(report.get('recovery_counts') == recovery, 'E_EVIDENCE', 'Recovery execution/reuse counts differ')
    return dict(status=report['status'],report=str(path),report_sha256=sha256(path),heldout=False,
        original_formal_attempts_unchanged=True,recovery=recovery,**counts,
        rows=[{k:r.get(k) for k in ('dataset','seed','status','code','error','elapsed_seconds','recovery_elapsed_seconds','metrics','comparison')} for r in report['runs']])


def complete_multivi(folder):
    """Keep observed full fits separate from both short traces and delivery acceptance."""
    path = folder / 'report.json'
    if not path.exists():
        return dict(status='not_run', completed_scientific_fits=0, delivery_acceptance=False)
    report = read_json(path)
    require(report['status'] != 'running', 'E_UPSTREAM', 'Full observation is still running')
    protocol = read_json(folder / 'protocol.json')
    verify_files(protocol['files'])
    require(sha256(folder / 'protocol.json') == report['protocol_sha256'], 'E_CHECKSUM', 'Full observation protocol changed')
    rows = []
    for row in report['runs']:
        item = {k:row[k] for k in ('mode','status','elapsed_seconds','code','error',
                'returncode','container_state','runtime_identity_before','runtime_identity_after') if k in row}
        if row['status'] == 'completed_observed_original_call':
            dest = Path(row['output']); trace = read_json(dest / 'trace.json')
            require(trace['status'] == 'completed_original_call' and trace['train_completed']
                    and trace['latent_completed'], 'E_EVIDENCE', 'Incomplete trace cannot count as a complete fit')
            verify_files(row['output_files'])
            require(sha256(dest / 'trace.json') == row['trace_sha256'] and
                    sha256(dest / 'events.jsonl') == row['events_sha256'] == trace['events_sha256'],
                    'E_CHECKSUM', 'Full observation trace changed')
            epochs = set()
            final_event = None
            stopping_state = None
            final_representation = None
            with (dest / 'events.jsonl').open(encoding='utf8') as stream:
                for line in stream:
                    event = json.loads(line)
                    if event['event'] == 'on_train_epoch_end': epochs.add(event['epoch'])
                    if event['event'] == 'train_return':
                        stopping_state = dict(epoch=event['epoch'], step=event['step'],
                            callbacks=event['snapshot']['callbacks'], metrics=event['snapshot']['metrics'])
                    if event['event'] == 'latent_return': final_representation=event['representation']
                    final_event = {k:event[k] for k in ('event','epoch','step','elapsed_seconds')}
            item.update(training_steps=trace['training_steps'], completed_training_epochs=len(epochs),
                        events=trace['events'], final_event=final_event,
                        train_completed=trace['train_completed'], latent_completed=trace['latent_completed'],
                        stopping_state=stopping_state, final_representation=final_representation)
        rows.append(item)
    require(report['completed_scientific_fits'] == sum(r['status'] == 'completed_observed_original_call' for r in rows),
            'E_EVIDENCE', 'Completed-fit count differs from actual terminal rows')
    return dict(status=report['status'], report=str(path), report_sha256=sha256(path),
        planned_calls=protocol['planned_runs'], attempted_calls=len(rows), runs=rows,
        completed_scientific_fits=report['completed_scientific_fits'],
        observed_fidelity_passed=report.get('observed_fidelity_passed', False),
        fresh_entrypoint_fidelity=report.get('fidelity'),
        unchanged_historical_reference=report.get('historical_reference_comparison'),
        native_repeat=report.get('native_repeat_comparison'),
        trace_comparisons=[{k:v for k,v in c.items() if k not in ('first_difference','difference_locations')}
            | {'first_difference': None if not c['first_difference'] else
               {k:c['first_difference'][k] for k in ('index','event','epoch','step','differing_keys')}}
            for c in report.get('comparisons',[])],
        original_request_deadline_seconds=protocol['original_request_deadline_seconds'],
        applied_observation_deadline_seconds=protocol['inner_deadline_seconds'],
        runtime_includes_observer_overhead=True, delivery_acceptance=False)


def multivi(folder):
    report = read_json(folder / 'report.json')
    require(report['status'] != 'running', 'E_UPSTREAM', 'Diagnostic is still running')
    verify_files(read_json(folder / 'protocol.json')['files'])
    steps = 0
    for row in report['runs']:
        if row['status'] == 'captured_not_analysis':
            output = Path(row['output']); trace = read_json(output / 'trace.json')
            require(sha256(output / 'trace.json') == row['trace_sha256'] and
                    sha256(output / 'events.jsonl') == row['events_sha256'] == trace['events_sha256'],
                    'E_CHECKSUM', 'Observed training evidence changed')
            steps += trace['training_steps']
    return dict(status=report['status'], report=str(folder / 'report.json'),
        report_sha256=sha256(folder / 'report.json'), attempted_runs=len(report['runs']),
        completed_traces=sum(r['status'] == 'captured_not_analysis' for r in report['runs']),
        completed_scientific_fits=0, observed_training_steps=steps,
        comparisons=[dict(left=Path(c['left']).parent.parent.name,
                          right=Path(c['right']).parent.parent.name,
                          equal_except_elapsed_and_python_rng=c['equal_ignoring_time_and_python_rng'],
                          differing_events=c['differing_events'],
                          python_rng_differing_events=c['python_rng_differing_events'],
                          first_difference=None if not c['first_difference'] else
                            {k:c['first_difference'][k] for k in ('index','event','epoch','step','differing_keys')})
                     for c in report.get('comparisons', [])])


def pycis(folder):
    report = read_json(folder / 'report.json')
    require(report['status'] != 'running', 'E_UPSTREAM', 'Native observation is still running')
    protocol = read_json(folder / 'protocol.json')
    verify_files(protocol['files'])
    verify_files(report['traces'])
    traces = []
    for path in (folder / 'output').glob('worker-*.jsonl'):
        events = [json.loads(line) for line in path.read_text(encoding='utf8').splitlines()]
        begun = {}; durations = []
        for event in events:
            key = (event['function'], event.get('invocation'))
            if event['event'] == 'call': begun[key] = event['elapsed_seconds']
            if event['event'] == 'return':
                require(key in begun, 'E_TRACE', 'Unmatched stage return')
                durations.append(dict(function=event['function'], invocation=event['invocation'],
                                      seconds=event['elapsed_seconds'] - begun.pop(key)))
        init = [x['seconds'] for x in durations if x['function'] == '_initialize']
        samples = [x['seconds'] for x in durations if x['function'] == '_sample_topics']
        resources = [(event['elapsed_seconds'], event['cgroup_v2']) for event in events if event.get('cgroup_v2')]
        traces.append(dict(path=str(path), initialization_seconds=init[0] if init else None,
            completed_sampling_iterations=len(samples), sampling_seconds=samples,
            sampling_median_seconds=statistics.median(samples) if samples else None,
            full_150_iteration_extrapolation_seconds=(init[0] + statistics.median(samples) * 150)
                if init and len(samples) >= 3 else None,
            extrapolation_limit='Not a completed fit or a measured total; excludes startup/postprocessing and assumes later sampling speed is similar.',
            last_resource_observation_elapsed_seconds=resources[-1][0] if resources else None,
            maximum_recorded_cgroup_memory_peak_bytes=max((value.get('memory_peak_bytes', 0) for _,value in resources), default=None),
            resource_coverage='Stage-boundary counter snapshots only; a later unrecorded peak remains possible if the process was interrupted.',
            unfinished_stages=[dict(function=k[0], invocation=k[1]) for k in begun]))
    log = (folder / 'runtime.log').read_bytes()
    counters = folder / 'output/observer-resources.json'
    return dict(status=report['status'], code=report.get('code'), report=str(folder / 'report.json'),
        report_sha256=sha256(folder / 'report.json'), elapsed_seconds=report['elapsed_seconds'],
        completed_scientific_fits=report['completed_scientific_fits'],
        container_state=report.get('container_state'), returncode=report.get('returncode'),
        timer_sent_term=b'sending signal TERM' in log, timer_sent_kill=b'sending signal KILL' in log,
        requested_execution=report.get('requested_execution'),
        actual_container_limits=protocol.get('actual_container_limits'),
        applied_deadline_seconds=report.get('prospective_container_deadline_seconds'),
        runtime_identity_before=report.get('runtime_identity_before'),
        runtime_identity_after=report.get('runtime_identity_after'),
        final_observed_resources=read_json(counters) if counters.exists() else None,
        post_run_runtime_check=read_json(folder / 'post-run-runtime.json') if (folder / 'post-run-runtime.json').exists() else None,
        observations=traces, packaging_acceptance=False)


def main(output):
    target = Path(output).resolve()
    require(not target.exists(), 'E_OUTPUT_EXISTS', 'Never replace an earlier summary')
    primary = ROOT / 'artifacts/formal-recovery-20261126/heldout-batch-plan-04/batch.json'
    require(sha256(primary) == 'b0013a5919f72100ccbd503a3326104f6ab74b1032b6b7cf8626088565bcff1e',
            'E_FROZEN', 'Original formal batch changed')
    queue = continuation(BASE / 'continuation-queue-01')
    short, long, native, full = multivi(SHORT), multivi(LONG), pycis(PYCI), complete_multivi(COMPLETE)
    extended_native = pycis(BASE / 'pycistopic-low-overhead-05') if (BASE / 'pycistopic-low-overhead-05/report.json').exists() else dict(status='not_run',completed_scientific_fits=0)
    seed_prior = seed_checks(BASE / 'recovered-scpred-seeds-01')
    recovery_folder = BASE / 'recovered-scpred-seeds-02'
    seed_result = seed_checks(recovery_folder) if (recovery_folder/'report.json').exists() else seed_prior
    seed_statistics = dict(status='not_run_requires_six_passed_pairs')
    if seed_result['passed_comparisons']==6:
        path = BASE / 'recovered-scpred-seed-summary-01/report.json'
        require(path.is_file(), 'E_UPSTREAM', 'Complete seed comparisons require their descriptive summary before delivery')
        statistics_report = read_json(path)
        require(statistics_report['status']=='completed_descriptive_seed_summary', 'E_UPSTREAM', 'Seed summary is incomplete')
        verify_files(statistics_report['source_files'])
        for relative, expected in statistics_report['outputs'].items():
            require(sha256(path.parent/relative)==expected, 'E_CHECKSUM', 'Seed summary table changed')
        seed_statistics = dict(status=statistics_report['status'], report=str(path), sha256=sha256(path),
            new_fits=0, scope='Technical seed repeats; labeled-query and score-availability denominators retained.')
    failed_observer = BASE / 'multivi-epochs-01/report.json'
    first_pyci = ROOT / 'artifacts/failure-completion-20261127/pycistopic-low-overhead-02/report.json'
    checks = [BASE / 'multivi-deadline-01/report.json', BASE / 'pycis-hard-deadline-01/report.json',
              BASE / 'transport-checkpoint-01/report.json']
    tests = []
    for name in ('epoch-comparator-tests.xml', 'exit-evidence-tests.xml', 'transport-failure-tests.xml', 'progress-state-tests.xml',
                 'recovered-arena-gate-tests.xml', 'reference-binding-tests.xml', 'training-summary-tests.xml', 'training-delivery-tests-06.xml',
                 'multivi-prefix-tests.xml', 'recovered-seed-selection-tests.xml', 'continuation-summary-tests.xml',
                 'frozen-source-archive-tests.xml', 'seed-summary-tests.xml', 'seed-mount-recovery-tests.xml'):
        path = BASE / name; suites = ET.parse(path).getroot().findall('testsuite')
        require(suites and all(int(s.get('failures', 0)) == 0 and int(s.get('errors', 0)) == 0
                              for s in suites), 'E_TESTS', 'Targeted check failed')
        tests.append(dict(path=str(path), sha256=sha256(path),
                          passed=sum(int(s.get('tests', 0)) - int(s.get('skipped', 0)) for s in suites)))
    arena_path = BASE / 'recovered-arena-summary-01/acceptance.json'
    arena = read_json(arena_path) if arena_path.exists() else None
    require(arena is not None or not (BASE / 'recovered-arena-analysis-01/report.json').exists(),
            'E_UPSTREAM', 'An attempted arena needs its terminal evidence summary; do not label it not_run')
    if arena:
        require(arena['status'] == 'terminal_arena_evidence', 'E_UPSTREAM', 'Arena not terminal')
    recheck_path = BASE/'recovery-summary-delivery-recheck-01.xml'
    recheck_suites = ET.parse(recheck_path).getroot().findall('testsuite')
    require(recheck_suites and all(int(s.get('failures',0))==int(s.get('errors',0))==0 for s in recheck_suites),
            'E_TESTS','Recovery summary/delivery recheck failed')
    result = dict(status='terminal_diagnostic_evidence', created_utc=datetime.now(timezone.utc).isoformat(),
        source_version='Controller 0.8.1 unchanged; new evaluation utilities recorded separately',
        new_model_calls=0, monetary_cost=None, new_method_images=0, new_sif_images=0,
        scope='Full public inputs and native algorithms; truncated traces, completed observed fits and delivery acceptance are counted separately.',
        frozen_source_archive=verify_source_archive(BASE/'frozen-source-snapshot-01'),
        primary_batch_sha256=sha256(primary), primary_outcomes_changed=False,
        primary_counts=dict(passed=4, failed=5, blocked=3),
        short_multivi=short, long_multivi=long, complete_multivi=full, pycistopic=native,
        pycistopic_extended_budget=extended_native, recovered_scpred_seeds=seed_result,
        seed_statistics=seed_statistics, continuation_queue=queue, seed_pre_recovery_attempt=seed_prior,
        preserved_attempts=[dict(path=str(p), sha256=sha256(p), status=read_json(p)['status'])
                            for p in (failed_observer, first_pyci, BASE / 'pycistopic-low-overhead-03/report.json')],
        host_interruption=read_json(BASE / 'host-interruption-01/summary.json'),
        runtime_fixtures=[dict(path=str(p), sha256=sha256(p), status=read_json(p)['status'],
                              new_scientific_fits=0) for p in checks],
        software_tests=dict(new_targeted_passed=sum(t['passed'] for t in tests),
                            full_regression='not_rerun; controller unchanged', evidence=tests,
                            repeated_recheck=dict(path=str(recheck_path),sha256=sha256(recheck_path),
                                passed=sum(int(s.get('tests',0))-int(s.get('skipped',0)) for s in recheck_suites),
                                additive_to_unique_test_count=False)),
        diagnostic_completed_new_scientific_fits=native['completed_scientific_fits'] + full['completed_scientific_fits'] + extended_native['completed_scientific_fits'],
        arena_increment=(dict(report=str(arena_path), sha256=sha256(arena_path),
            status=arena['execution_status'], new_execution_status_counts=arena['new_execution_status_counts'],
            reused_runtime_results=arena['reused_runtime_results'],
            new_independent_native_fits=arena['independent_new_native_fits'],
            comparisons=arena['new_generated_third_data_comparisons'],
            baseline_and_generated_fidelity=arena['independent_fidelity_status_counts'],
            reused_independent_native_fits=arena['reused_independent_native_fits']) if arena else dict(status='not_run')),
        independent_human_controls='not_run_waiting_real_operators',
        additional_readonly_observations=[dict(path=str(p), sha256=sha256(p)) for p in
            [BASE / 'multivi-observer-fidelity-01.json', BASE / 'multivi-first-call-comparison-01.json',
             BASE / 'multivi-package-audit-01/receipt.json', BASE / 'multivi-dependency-audit-01.json',
             BASE / 'multivi-observer-limitations-01.json', BASE / 'multivi-observer-import-order-01.json',
             BASE / 'cache-migration-cleanup-01.json',
             BASE / 'scpred-seed-source-audit-01/report.json',
             BASE / 'scpred-applicability-audit-01.json', BASE / 'multivi-historical-geometry-01.json',
             BASE / 'multivi-figure-02/provenance.json', BASE / 'multivi-figure-02/layout-review.json',
             BASE / 'scpred-seed-figure-01/provenance.json', BASE / 'scpred-seed-figure-01/layout-review.json',
             BASE / 'pycistopic-completion-audit-01.json',
             BASE / 'scpred-mount-failure-audit-01/report.json',
             BASE / 'scpred-failure-classification-01.json',
             BASE / 'delivery-attempt-01.json',
             BASE / 'scpred-recovery-resources-01.json',
             BASE / 'disk-assistance-01.json', *sorted(BASE.glob('disk-recheck-*.json')),
             *sorted(BASE.glob('multivi-live-prefix-*.json'))] if p.is_file()],
        prepared_seed_experiment=dict(status=seed_result['status'] if seed_result['status']!='not_run' else 'prepared_not_executed',
            lock=str(BASE / 'recovered-scpred-seed-selection-01/lock.json'),
            lock_sha256=sha256(BASE / 'recovered-scpred-seed-selection-01/lock.json'),
            planned_adapter_analyses=6, planned_independent_reference_fits=6,
            limitation='Actual runs are counted in recovered_scpred_seeds; preparation alone is not execution. Original blocked attempts are retained.'),
        developer_interventions=['Created stage observers and bounded evaluator variants.',
            'One observer failed the original nonempty-output guard before training; changed to lazy logging in a new attempt.',
            'Recovered stopped-container evidence after an unexpected WSL restart; initiating actor unknown.',
            'Created a separate replay with prelaunch ownership checkpoints and separated transport/inspection errors.',
            'Prepared a serial development continuation and bound recovered scPred to the previously selected seed requests.',
            'Preserved a D-drive bind-mount launch failure; a separate recovery reuses accepted seed outputs and binds checksum-identical SSD copies for missing native calls.',
            'Added post-hoc diagnostic figures and a missing-score-aware seed summary; neither changes scientific acceptance.'],
        scientific_algorithm_edits=False, frozen_comparators_changed=False,
        scientific_acceptance=dict(multivi_second_input='failed_previous; new observations do not replace frozen acceptance',
            pycistopic_packaging=('not_run_after_one_extended_budget_native_fit'
                if extended_native['completed_scientific_fits']==1 else 'blocked_native_feasibility'),
            pycistopic_second_full_input_extended_budget='not_run',
            direct_external_hpc='not_run', profile_lifecycle_promotion=False))
    write_json(target, result); print(target)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--output', required=True)
    main(parser.parse_args().output)

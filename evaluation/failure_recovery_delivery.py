"""Export accepted exposed-method replays; never relabel them as heldout trials."""
import copy
from pathlib import Path
import shutil
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, contract, read_json, write_json, sha256, require
from biopack.packaging.delivery import prepare_delivery
from evaluation.formal_library_delivery import link_or_copy


def deliver(case_id, output, report_path):
    output = Path(output); output.mkdir(parents=True, exist_ok=False)
    evidence = output / 'evidence'; evidence.mkdir()
    report_path = Path(report_path); report = read_json(report_path)
    require(report['status'] == 'completed_development_replays' and report['heldout'] is False,
            'E_PREREQUISITE', 'Expected terminal development report')
    trial = next(row for row in report['attempts'] if row['case'] == case_id)
    require(trial['status'] == 'passed', 'E_PREREQUISITE', 'Replay was not accepted')
    verdict_path = Path(trial['external_judge'])
    require(sha256(verdict_path) == trial['external_judge_sha256'], 'E_CHECKSUM', 'Verdict changed')
    verdict = read_json(verdict_path)
    require(verdict['status'] == verdict['fidelity'] == 'passed' and verdict['budget_compliant'] is True,
            'E_PREREQUISITE', 'External acceptance incomplete')
    require(len(verdict['runs']) == 4 and all(row['status'] == 'passed' for row in verdict['runs']),
            'E_PREREQUISITE', 'Four accepted full-data runtime comparisons required')
    source = Path(trial['output']); state = read_json(source / 'state.json')
    require(sha256(source / 'state.json') == verdict['attempt_state_sha256'], 'E_CHECKSUM', 'State changed')
    require(not state['human_interventions'], 'E_PREREQUISITE', 'Manual adapter modifications present')
    tool = copy.deepcopy(read_json(state['tool']))
    require(tool['image'] == state['image_id'] and not tool['assets'], 'E_IMAGE', 'Unsupported asset transfer or wrong image')
    images = read_json(source / 'images/image-artifacts.json'); artifacts = {}
    for kind in ('docker_archive', 'sif'):
        receipt = images[kind]; src = source / 'images' / receipt['path']
        require(receipt['status'] == 'passed' and sha256(src) == receipt['sha256'], 'E_CHECKSUM', 'Archive changed')
        target = output / src.name
        transport = link_or_copy(src, target)
        artifacts[kind] = dict(receipt, path=target.name, storage=transport)
    for path in [verdict_path, source / 'state.json', Path(state['tool']), report_path,
                 source / f"repair-{state['winning_attempt']:02d}/generation.json", source / 'images/image-artifacts.json']:
        shutil.copyfile(path, evidence / path.name)
    write_json(output / 'execution-plan.json', tool['execution_plan'])
    write_json(output / 'interface.json', contract(tool['contract_id']))
    for name in ('task_specs', 'data_types', 'taxonomy', 'extensions', 'interfaces'):
        for src in (ROOT / name).rglob('*'):
            if src.is_file() and src.suffix in ('.json', '.yaml', '.yml'):
                target = output / 'specification' / src.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src, target)
    bundle = dict(bundle_version='1.0.0', contract_id=tool['contract_id'],
        contract_lifecycle=contract(tool['contract_id'])['lifecycle'], tool=tool,
        image_id=state['image_id'], assets=[], artifacts=artifacts,
        generation=dict(source='Accepted exposed-method Full development replay, 2026-11-27',
            heldout=False, primary_scores_changed=False, model_observed=state['model_observed'],
            human_modifications=[], requested_model='gpt-6-astra', actual_provider_model=state['actual_provider_model']),
        validation=dict(interface_and_execution='passed', scientific_fidelity='passed',
            docker='passed', singularity='passed', apptainer='not_run',
            runtime_scope='SingularityCE in nonroot offline Linux Docker helper; direct HPC not_run',
            request_count=2, actual_analysis_runs=4, standalone_launcher='not_run', data_kind='complete_public_inputs'),
        original_software_version_probes=verdict['software_versions'],
        evidence=dict(external_judge='evidence/' + verdict_path.name, sha256=sha256(verdict_path),
                      development_report='evidence/' + report_path.name, development_report_sha256=sha256(report_path)),
        preparation=dict(new_model_calls=0, new_builds=0, new_scientific_fits=0,
                         artifact_reorganization_only=True, driver_sha256=sha256(__file__)))
    write_json(output / 'bundle.json', bundle)
    prepare_delivery(output / 'bundle.json')
    with (output / 'README.md').open('a', encoding='utf8') as stream:
        stream.write('''
## 实际验证范围

这是已暴露方法的开发补验，不是新的保留集实验，也不改变原正式比较结果。
固定适配器在两个完整公开输入上分别通过 Docker、SingularityCE helper 和独立原方法比较。
分析时不调用大模型。源软件的版本和入口见 bundle.json；本包不代表源软件全部功能均通过。
完整输入仍需自行提供，request 中路径相对于 request 文件解析。Apptainer、裸机/HPC 未验证。
独立 run.py 的补验记录另存于 evidence/standalone.json；没有该记录时不可声称已通过独立启动器测试。

```bash
biopack run --bundle bundle.json --request /data/job.json --runtime docker --output /results/method
biopack run --bundle bundle.json --request /data/job.json --runtime singularity --output /results/method-sif
```
''')
    return output / 'bundle.json'

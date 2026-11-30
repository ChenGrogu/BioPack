"""Export an accepted Full-arm component without rebuilding or editing code."""
import argparse
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, contract, read_json, write_json, sha256, require
from biopack.packaging.delivery import prepare_delivery

STUDY = Path('D:/BioPack/formal-study-20261125')
SSD = ROOT / 'artifacts/formal-recovery-20261126'


def deliver(case_id, output, batch_path):
    output = Path(output)
    output.mkdir(exist_ok=False)
    evidence = output / 'evidence'
    evidence.mkdir()
    batch_path = Path(batch_path)
    batch = read_json(batch_path)
    require(batch['status'] in ('completed_eligible_attempts_and_recorded_blocked_rows', 'interrupted_incomplete'), 'E_PREREQUISITE', 'Source batch must be terminal')
    trial = next(r for r in batch['attempts'] if r['case'] == case_id and r['arm'] == 'full')
    require(trial['status'] == 'passed', 'E_PREREQUISITE', 'Only accepted Full trials are eligible')
    verdict_path = Path(trial['external_judge'])
    require(sha256(verdict_path) == trial['external_judge_sha256'], 'E_CHECKSUM', 'Verdict changed')
    verdict = read_json(verdict_path)
    require(verdict['status'] == 'passed' and verdict['fidelity'] == 'passed' and verdict['budget_compliant'] is True,
            'E_PREREQUISITE', 'Incomplete external acceptance')
    require(len(verdict['runs']) == 4 and all(r['status'] == 'passed' for r in verdict['runs']),
            'E_PREREQUISITE', 'Four accepted full-data runs required')
    source = Path(trial['output'])
    state = read_json(source / 'state.json')
    require(sha256(source / 'state.json') == verdict['attempt_state_sha256'], 'E_CHECKSUM', 'Accepted state changed')
    require(not state['human_interventions'], 'E_PREREQUISITE', 'Generated component was manually edited')
    tool = read_json(state['tool'])
    require(tool['image'] == state['image_id'] and not tool['assets'], 'E_IMAGE', 'Image mismatch or unsupported asset transfer')
    receipts = read_json(source / 'images/image-artifacts.json')
    artifacts = {}
    for kind in ('docker_archive', 'sif'):
        receipt = receipts[kind]
        src = source / 'images' / receipt['path']
        require(receipt['status'] == 'passed' and sha256(src) == receipt['sha256'], 'E_CHECKSUM', 'Image archive changed')
        target = output / src.name
        try:
            os.link(src, target)
            transport = 'same_volume_hardlink_not_independent_backup'
        except OSError:
            shutil.copyfile(src, target)
            transport = 'verified_copy'
        require(sha256(target) == receipt['sha256'], 'E_CHECKSUM', 'Delivery image differs')
        artifacts[kind] = dict(receipt, path=target.name, storage=transport)
    shutil.copyfile(batch_path, evidence / 'source-batch.json')
    sources = [verdict_path, source / 'state.json', Path(state['tool']),
               source / f"repair-{state['winning_attempt']:02d}/generation.json",
               source / 'images/image-artifacts.json']
    for path in sources:
        shutil.copyfile(path, evidence / path.name)
    write_json(output / 'execution-plan.json', tool['execution_plan'])
    write_json(output / 'interface.json', contract(tool['contract_id']))
    for name in ('task_specs', 'data_types', 'taxonomy', 'extensions', 'interfaces'):
        for src in (ROOT / name).rglob('*'):
            if src.is_file() and src.suffix in ('.json', '.yaml', '.yml'):
                target = output / 'specification' / src.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, target)
    bundle = dict(bundle_version='1.0.0', contract_id=tool['contract_id'],
        contract_lifecycle=contract(tool['contract_id'])['lifecycle'], tool=tool,
        image_id=state['image_id'], assets=[], artifacts=artifacts,
        generation=dict(source='Accepted frozen Full-arm trial', model_observed=state['model_observed'],
                        human_modifications=[], requested_model='gpt-6-astra', actual_provider_model=state['actual_provider_model']),
        validation=dict(interface_and_execution='passed', scientific_fidelity='passed',
                        docker='passed', singularity='passed', apptainer='not_run',
                        runtime_scope='SingularityCE in nonroot offline Linux Docker helper; direct HPC not_run',
                        request_count=2, actual_analysis_runs=4, standalone_launcher='not_run'),
        original_software_version_probes=verdict['software_versions'],
        evidence=dict(external_judge='evidence/' + verdict_path.name, sha256=sha256(verdict_path), source_batch='evidence/source-batch.json', source_batch_sha256=sha256(batch_path)),
        preparation=dict(new_model_calls=0, new_builds=0, new_scientific_fits=0,
                         artifact_reorganization_only=True, driver_sha256=sha256(__file__)))
    write_json(output / 'bundle.json', bundle)
    receipt = prepare_delivery(output / 'bundle.json')
    guide = output / 'README.md'
    with guide.open('a', encoding='utf8') as stream:
        stream.write('''
## 本次实际范围

这是正式 Full 组已通过独立验收的固定适配器。两个完整真实输入分别完成 Docker 和 SingularityCE helper 分析，四次结果通过原方法比较。不是整个源软件所有功能或原论文生物学结论的复现，也不是从空白环境安装的对照。

原方法版本见 bundle.json 的 original_software_version_probes，来源与真实入口见 tool.source 和 tool.original_entrypoint。输入、参数、输出及全部 schema 引用保留在 interface.json 和 specification/。

本步骤只整理已有产物。新复制的 run.py 尚无独立启动器实跑结论；先前容器分析记录位于 evidence/。镜像可能使用同卷硬链接，不是独立备份。既有输入不包含在本目录中。SingularityCE helper 验证不代表目标 HPC 或 Apptainer 已实测。

已有 BioPack 控制端也可使用统一入口：

```bash
biopack run --bundle bundle.json --request /data/job.json --runtime docker --output /results/method
biopack run --bundle bundle.json --request /data/job.json --runtime singularity --output /results/method-sif
```
''')
    write_json(output / 'checksums.json', {p.relative_to(output).as_posix(): sha256(p)
        for p in output.rglob('*') if p.is_file() and p.name not in ('image.docker.tar', 'image.sif', 'checksums.json')})
    return dict(status='prepared_from_accepted_image_not_new_analysis', output=str(output),
                image_id=state['image_id'], bundle_sha256=sha256(output / 'bundle.json'),
                delivery_file_check=receipt['status'], standalone_launcher='not_run')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', required=True)
    parser.add_argument('--batch', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    result = deliver(args.case, args.output, args.batch)
    write_json(Path(args.output) / 'preparation.json', result)
    print(result)

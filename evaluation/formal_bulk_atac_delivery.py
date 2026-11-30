"""Package an accepted development chain without rebuilding or new fits.

Three original programs share one OCI/SIF environment. The original chain
report must have passed before export; a new launcher path remains untested
until it is actually executed. Existing failures are never reclassified.
"""
import argparse
import copy
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require, contract
from biopack.arena import archive_source_ids
from evaluation.experiment_judge import native_bulk

SSD = ROOT / 'artifacts/formal-recovery-20261126'


def validate_stages(report, protocol):
    require(report['status'] == 'passed', 'E_UPSTREAM', 'Complete count and differential chain must pass first')
    reused = [r['sample'] for r in report['original_count_references_reused']]
    samples, views = protocol['samples'], protocol['views']
    require(len(samples) == len(set(samples)) == 4 and len(views) == len(set(views)) == 2
            and len(reused) == len(set(reused)) == 2 and set(reused) <= set(samples),
            'E_EVIDENCE', 'Expected four complete samples, two views and two reused references')
    expected = {'build_complete_input_guard', 'oci_and_native_sif', 'assemble_complete_views'}
    expected |= {'count_' + s + '_' + r for s in samples for r in ('docker', 'singularity')}
    expected |= {'native_count_' + s for s in samples if s not in reused}
    expected |= {v + '_' + m + '_' + r for v in views for m in ('pydeseq2', 'edger')
                 for r in ('docker', 'singularity', 'native')}
    actual = [r['stage'] for r in report['runs']]
    require(len(actual) == len(set(actual)) and set(actual) == expected
            and all(r['status'] == 'passed' for r in report['runs']),
            'E_EVIDENCE', 'Missing, repeated or unaccepted chain stages')


def export(output):
    source = SSD / 'bulk-atac-complete-recovery-03'
    report_path = source / 'report.json'
    original_report_sha = sha256(report_path)
    report = read_json(report_path)
    protocol = read_json(source / 'protocol.json')
    require(sha256(report_path) == original_report_sha
            and sha256(source / 'protocol.json') == report['protocol_sha256'], 'E_FROZEN', 'Chain evidence changed')
    validate_stages(report, protocol)
    expected = {'featurecounts-atac-paired', 'pydeseq2-atac-biological', 'edger-atac-biological'}
    methods = read_json(source / 'tools.json')['tools']
    require({t['tool_id'] for t in methods} == expected and len(methods) == 3,
            'E_PROTOCOL', 'Expected the three measured programs in the shared environment')
    converted = next(r for r in report['runs'] if r['stage'] == 'oci_and_native_sif')
    image = report['image_id']
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    record = dict(status='preparing', created_utc=datetime.now(timezone.utc).isoformat(),
        driver_sha256=sha256(__file__), image_id=image, source_report_sha256=original_report_sha,
        methods=[], artifacts={}, new_scientific_analyses=0, new_images_built=0, new_model_calls=0,
        automatic_packaging=False, formal_primary_scores_changed=False,
        standalone_launcher='not_run', direct_hpc='not_run', hardlinks_are_not_independent_backups=True)
    try:
        evidence = output / 'evidence'
        evidence.mkdir()
        for name in ('report.json', 'protocol.json', 'tools.json', 'assembly.json'):
            shutil.copyfile(source / name, evidence / name)
        for view in protocol['views']:
            for method in ('pydeseq2', 'edger'):
                origin = source / 'differential' / view / method / 'original'
                sif_check = read_json(origin / 'sif-comparison.json')
                require(sif_check['status'] == 'passed'
                        and sha256(origin / 'comparison.json') == sif_check['reference_comparison_sha256'],
                        'E_EVIDENCE', 'Independent comparison evidence is missing or changed')
                native_check = read_json(origin / 'comparison.json')
                require(native_check['status'] == 'passed'
                        and sha256(origin / 'reference.tsv') == native_check['reference_sha256'],
                        'E_EVIDENCE', 'Native reference differs from its accepted comparison')
                dest = evidence / view / method
                dest.mkdir(parents=True)
                for name in ('comparison.json', 'sif-comparison.json'):
                    shutil.copyfile(origin / name, dest / name)
                columns = ({'effect': 'log2FoldChange', 'statistic': 'stat', 'pvalue': 'pvalue', 'padj': 'padj'}
                           if method == 'pydeseq2' else
                           {'effect': 'logFC', 'statistic': 'F', 'pvalue': 'PValue', 'padj': 'FDR'})
                sif_output = origin.parent / 'singularity'
                # Directly check the retained SIF output against the native
                # table, rather than inferring tolerance transitively through Docker.
                check = native_bulk(sif_output, origin, columns)
                check.update(new_scientific_fits=0, runtime='singularity_helper',
                    output_sha256=sha256(sif_output / 'core.tsv'),
                    reference_sha256=sha256(origin / 'reference.tsv'),
                    comparator_sha256=sha256(ROOT / 'evaluation/experiment_judge.py'))
                write_json(dest / 'direct-sif-original-comparison.json', check)
        for key, filename in [('docker_archive', 'image.docker.tar'), ('sif', 'image.sif')]:
            receipt = converted['artifacts'][key]
            origin = Path(converted['folder']) / receipt['path']
            require(receipt['status'] == 'passed' and sha256(origin) == receipt['sha256'],
                    'E_CHECKSUM', 'Existing artifact differs from its conversion receipt')
            dest = output / filename
            try:
                os.link(origin, dest)
                storage = 'same_volume_hardlink'
            except OSError:
                shutil.copyfile(origin, dest)
                storage = 'verified_copy'
            require(sha256(dest) == receipt['sha256'], 'E_CHECKSUM', 'Delivered artifact differs')
            record['artifacts'][key] = dict(status='passed', path=filename, sha256=receipt['sha256'],
                size_bytes=dest.stat().st_size, storage=storage)
        _, image_ids = archive_source_ids(output / 'image.docker.tar')
        require(image in image_ids, 'E_IMAGE', 'Archive does not contain accepted OCI identity')
        shutil.copyfile(ROOT / 'biopack/standalone.py', output / 'run.py')
        for directory in ('task_specs', 'data_types', 'taxonomy', 'extensions', 'interfaces'):
            for origin in (ROOT / directory).rglob('*'):
                if origin.is_file() and origin.suffix in ('.json', '.yaml', '.yml'):
                    dest = output / 'specification' / origin.relative_to(ROOT)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(origin, dest)
        for original in methods:
            tool = copy.deepcopy(original)
            require(not tool.get('assets'), 'E_ASSET', 'Unexpected assets require a separate preparation receipt')
            tool.update(image=image, sif='image.sif')
            cid = tool['contract_id']
            spec = contract(cid)
            name = tool['tool_id']
            write_json(output / (name + '.interface.json'), spec)
            bundle = dict(bundle_version='1.0.0', contract_id=cid, contract_lifecycle=spec['lifecycle'],
                tool=tool, image_id=image, assets=[], artifacts=record['artifacts'],
                automatic_generation=False, origin='developer_prepared_complete_input_recovery',
                validation=dict(docker='passed', singularity='passed', apptainer='not_run',
                    scientific_fidelity='passed', standalone_launcher='not_run'),
                evidence=dict(path='evidence/report.json', sha256=sha256(evidence / 'report.json')),
                runtime_scope='Docker WSL; native SingularityCE in nonroot offline Docker helper. Direct HPC untested.')
            filename = name + '.bundle.json'
            write_json(output / filename, bundle)
            record['methods'].append(dict(tool_id=name, version=tool['version'], contract_id=cid,
                bundle=filename, sha256=sha256(output / filename)))
        guide = '''# 完整bulk ATAC开发验证包

本目录的featureCounts区域计数、PyDESeq2及edgeR差异分析共用一份Docker归档和一份原生SIF。通过bundle选择方法；计数与差异分析是不同接口，只有两个差异方法的相同接口请求承诺直接替换。

目标机安装Python 3.11+及所选容器运行时。分析不需要BioPack控制端、大模型或联网。复制整个目录，另行准备符合接口的输入和请求；相对输入路径相对于请求文件。完整原始BAM不重复放入此包。

```bash
python3 run.py --bundle featurecounts-atac-paired.bundle.json --request /data/count-job.json --runtime docker --output /results/counts
python3 run.py --bundle pydeseq2-atac-biological.bundle.json --request /data/differential-job.json --runtime docker --output /results/pydeseq2
python3 run.py --bundle edger-atac-biological.bundle.json --request /data/differential-job.json --runtime docker --output /results/edger
python3 run.py --bundle edger-atac-biological.bundle.json --request /data/differential-job.json --runtime singularity --output /results/edger-sif
```

计数输入为固定GRCh38区域集合与已声明过滤方式的配对BAM，计数单位为比对的两端与区域重叠的片段，不是插入位点或覆盖跨度。完整输入检查比较独立BAM统计与featureCounts分配总数；不一致时拒绝结果。差异分析输入为共同区域上的原始整数计数和生物样本设计。组装、坐标、区域版本、对象身份和比较方向均须与实际数据一致，不能只修改文件名或SHA256。

逐方法接口在*.interface.json，引用schema在specification/。evidence/report.json关联四份完整BAM、两个预定区域视图、各运行时和独立原方法比较。四培养物的细胞系与来源实验混杂，这些结果用于执行及一致性验证，不用于无混杂的生物学因果结论。此轮是失败后的开发恢复，不是原正式自动封装成功。

本操作只整理已经通过的产物，没有新增分析。此新目录的独立启动器路径尚待单独实跑；原生SIF已在非root离线Linux helper执行，未验证目标裸机/HPC。硬链接不是独立备份，归档存在也不等于运行通过。所有输入和产物仍须按校验值核对。
'''
        (output / 'README.md').write_text(guide, encoding='utf8')
        record['files'] = {p.relative_to(output).as_posix(): sha256(p) for p in output.rglob('*')
                           if p.is_file() and p.name not in ('image.docker.tar', 'image.sif')}
        require(sha256(report_path) == original_report_sha == sha256(evidence / 'report.json'),
                'E_FROZEN', 'Accepted source report changed during delivery')
        record['status'] = 'prepared_shared_artifacts_not_new_runtime_validation'
    except Exception as exc:
        record.update(status='incomplete', code=getattr(exc, 'code', 'E_DELIVERY'), error=str(exc))
    write_json(output / 'delivery-index.json', record)
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(export(args.output)['status'])

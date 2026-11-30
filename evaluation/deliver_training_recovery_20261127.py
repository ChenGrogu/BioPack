"""Package terminal diagnostics and evaluator source, not new method images."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import zipfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, require, sha256


def core_directory(receipt, result):
    """Resolve receipt-only runtime copies only through their signed parent link."""
    if not receipt.parent.name.startswith('runtime-evidence-'):
        return receipt.parent
    parent = receipt.parent.parent
    canonical = parent/'result.json'
    require(canonical.is_file(), 'E_EVIDENCE', 'Runtime receipt copy lacks its canonical parent')
    record = read_json(canonical)
    binding = record.get('original_runtime_reports', {}).get('result.json', {})
    require(binding.get('status')=='preserved' and
            (parent/binding.get('path','')).resolve()==receipt.resolve() and
            binding.get('sha256')==sha256(receipt),
            'E_EVIDENCE', 'Unbound or changed runtime receipt copy')
    require(record.get('status')=='passed' and record.get('outputs')==result.get('outputs') and
            all(record.get(k)==result.get(k) for k in ('contract_id','tool','version')),
            'E_EVIDENCE', 'Runtime receipt copy differs from canonical output identity')
    return parent


def copy_evidence_tree(root, destination):
    exclusions = {'work', 'cache', '__pycache__', '.pytest_cache'}
    allowed = {'.json','.jsonl','.log','.err','.out','.txt','.xml','.py','.R','.md','.tsv','.png','.pdf','.svg'}
    # Include checksum-bound scientific outputs even when their physical
    # format is H5AD. Inputs and unregistered trained-model files stay out.
    registered_outputs = {}
    for receipt in root.rglob('result.json'):
        if exclusions.intersection(receipt.relative_to(root).parts): continue
        require(not receipt.is_symlink() and receipt.resolve().is_relative_to(root.resolve()), 'E_PATH', 'Receipt escapes evidence tree')
        result = read_json(receipt)
        if result.get('status') != 'passed': continue
        core_root = core_directory(receipt, result).resolve()
        for descriptor in result.get('outputs', {}).values():
            output_path = (core_root / descriptor['path']).resolve()
            require(output_path.is_relative_to(root.resolve()) and output_path.is_relative_to(core_root),
                    'E_PATH', 'Registered output escapes evidence tree or result directory')
            require(sha256(output_path) == descriptor['sha256'], 'E_CHECKSUM', 'Registered output changed')
            registered_outputs[output_path] = descriptor['sha256']
    for path in root.rglob('*'):
        relative = path.relative_to(root)
        if relative.parts[:2] == ('multivi-package-audit-01', 'scvi'):
            continue  # Local inspection copy only; retain its version/hash receipt, not a second source distribution.
        if 'host-interruption-01' in relative.parts and path.name not in {
                'summary.json','container-recovery.json','sanitized-events.json','own-container.log','runtime-restored.json'}:
            continue  # Raw host inventories remain local; avoid sharing unrelated WSL/project names.
        if path.is_file() and not exclusions.intersection(relative.parts) and (path.suffix in allowed or path.resolve() in registered_outputs
                or path.name == 'cache-migration-path-check-02.stderr.bin'
                or (relative.parts[0]=='scpred-mount-failure-audit-01' and path.suffix=='.bin')):
            require(not path.is_symlink() and path.resolve().is_relative_to(root.resolve()),
                    'E_PATH', 'Evidence link escapes or aliases its declared source tree')
            dest = destination / relative; dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
            require(sha256(dest) == sha256(path), 'E_CHECKSUM', 'Copied evidence differs')


def main(output=None, acceptance_path=None):
    source = ROOT / 'artifacts/training-recovery-20261127'
    acceptance = Path(acceptance_path).resolve() if acceptance_path else source / 'acceptance.json'
    report = read_json(acceptance)
    require(report['status'] == 'terminal_diagnostic_evidence', 'E_UPSTREAM', 'Terminal summary required')
    target = Path(output).resolve() if output else Path('D:/BioPack/training-diagnostics-20261127')
    target.mkdir(parents=True, exist_ok=False)
    require(shutil.disk_usage(target).free > 1024**3, 'E_STORAGE', 'One GiB free reserve required')
    copy_evidence_tree(source, target / 'evidence/training-recovery')
    copy_evidence_tree(ROOT / 'artifacts/failure-completion-20261127/pycistopic-low-overhead-02',
              target / 'evidence/pycistopic-low-overhead-02')
    names = ['multivi_epoch_trace.py','multivi_epoch_diagnostic.py','multivi_long_epoch_diagnostic.py',
        'bounded_native_container_v2.py','bounded_native_container_v3.py',
        'check_image_deadline.py','check_retained_deadline.py','check_transport_checkpoint.py',
        'pycistopic_bounded_diagnostic_v2.py','pycistopic_bounded_diagnostic_v3.py','pycistopic_stage_trace.py','arena_recovery_preflight.py',
        'native_progress.py',
        'recovered_arena_increment.py','summarize_recovered_arena.py','multivi_complete_trace.py','multivi_complete_diagnostic.py',
        'recovered_arena_baseline_fidelity.py','plot_recovered_arena.py',
        'plot_multivi_complete_observation.py',
        'plot_scpred_seed_observations.py',
        'inspect_multivi_trace_prefix.py','recovered_scpred_seed_study.py',
        'training_continuation_queue_20261127.py',
        'summarize_recovered_scpred_seeds.py',
        'recover_scpred_seed_mount.py',
        'audit_scpred_seed_source.py',
        'audit_completed_pycistopic.py',
        'archive_frozen_evaluation_sources.py',
        'summarize_training_recovery_20261127.py','deliver_training_recovery_20261127.py',
        'tests/test_multivi_epoch_diagnostic.py','tests/test_bounded_native_container_v2.py','tests/test_bounded_native_container_v3.py','tests/test_native_progress.py',
        'tests/test_recovered_arena_increment.py','tests/test_recovered_arena_reference_binding.py',
        'tests/test_training_recovery_summary.py','tests/test_training_evidence_delivery.py',
        'tests/test_multivi_prefix_inspection.py','tests/test_recovered_scpred_seeds.py','tests/test_training_continuation_summary.py',
        'tests/test_frozen_source_archive.py','tests/test_scpred_seed_summary.py','tests/test_scpred_seed_mount_recovery.py']
    for name in names:
        dest = target / 'source/evaluation' / name; dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / 'evaluation' / name, dest)
    documents = {
        'training-recovery-20261127.md':'RESULTS-AND-NEXT-STEPS.md',
        'recovered-arena-20261127.md':'ARENA-REPLAY.md',
        'next-experiments-20261127.md':'NEXT-EXPERIMENTS.md',
        'interface-review-20261127.md':'INTERFACE-REVIEW.md',
        'history/training-recovery-checkpoint-20261127-1756.md':'HISTORICAL-CHECKPOINT.md',
        'history/training-recovery-checkpoint-20261127-2220.md':'HISTORICAL-CHECKPOINT-2220.md'}
    documentation_index = []
    for original, renamed in documents.items():
        source_document = ROOT / 'docs' / original
        contents = source_document.read_text(encoding='utf-8-sig')
        for before, after in documents.items():
            contents = contents.replace(']('+before, ']('+after)
        destination = target / renamed
        destination.write_text(contents, encoding='utf8')
        documentation_index.append(dict(source=str(source_document), source_sha256=sha256(source_document),
            destination=renamed, destination_sha256=sha256(destination),
            transformation='Local document links updated for exported filenames; content otherwise retained.'))
    write_json(target / 'documentation-index.json', documentation_index)
    shutil.copyfile(acceptance, target / 'acceptance.json')
    (target / 'README.md').write_text('''# 训练失败诊断补充包 — 2026-11-27

本包是当前 BioPack 0.8.1 源码及上一轮失败恢复源码补充包的诊断增量，不是新安装包或新方法镜像。
实际状态见 acceptance.json；完整训练数据、原镜像和上一轮离线方法包保留在原位置。
source/ 保存本轮新增观察和评估程序，evidence/ 保留成功观察、失败尝试、原始日志及冻结协议。
evidence/training-recovery/frozen-source-snapshot-01/ 另保存已逐文件核验的实验时源码，便于与后续工作区版本区分；其 index.json 记录历史路径与包内相对路径。
日志中的绝对路径指向实验时的位置；checksums.json 校验本包的相对路径。
工作目录、缓存、控制端状态、连接令牌和模型凭据不包含在本包中。
包含无关 WSL 项目名称的原始宿主清单保留在实验目录，本包只包含相关事件摘要及校验索引。
原方法产生的模型 pickle 如存在，保留在原结果目录；本证据包不加载或复制 pickle。
为定位差异而从已固定镜像复制的 scvi-tools 源码仅用于本地检查；本包包含版本与文件校验索引，不另行分发该源码副本。
前一轮源码增量为 D:/BioPack/failure-completion-20261127/recovery-supplement-02.zip。

短程观察使用完整公开输入，但不计为完整训练或原方法一致性通过。
完整双入口观察、与历史参考的比较和新增 arena 运行分别见 acceptance.json；只有对应终态证据才计入完成数。
旧正式比较、验收阈值和失败记录均未覆盖。没有新增方法镜像或 SIF，也没有调用大模型。
复跑命令、剩余缺口和下一步顺序见 RESULTS-AND-NEXT-STEPS.md。
论文展示接口的定义与生命周期复核见 INTERFACE-REVIEW.md；尚未完成的验证不因新增运行结果自动计为通过。
''', encoding='utf8')
    files = {p.relative_to(target).as_posix(): dict(sha256=sha256(p), bytes=p.stat().st_size)
             for p in target.rglob('*') if p.is_file()}
    write_json(target / 'checksums.json', files)
    archive = target / 'training-diagnostics-supplement.zip'
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as output:
        for name in sorted([*files, 'checksums.json']): output.write(target / name, name)
    with zipfile.ZipFile(archive) as output:
        require(output.testzip() is None, 'E_ARCHIVE', 'Archive CRC check failed')
    receipt = dict(status='passed', scope='Diagnostic evidence and source supplement only',
        destination=str(target), archive=str(archive), archive_sha256=sha256(archive),
        archive_bytes=archive.stat().st_size, files_excluding_checksum_index=len(files),
        acceptance_sha256=sha256(acceptance), new_method_images=0, new_complete_installers=0)
    write_json(target / 'delivery-index.json', receipt); write_json(source / 'delivery.json', receipt)
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output');parser.add_argument('--acceptance')
    args=parser.parse_args();main(args.output,args.acceptance)

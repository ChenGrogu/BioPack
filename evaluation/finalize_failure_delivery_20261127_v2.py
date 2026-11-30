"""Package the recovery addendum without credentials, registries or job databases."""
from pathlib import Path
import shutil
import sys
import zipfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require


def main():
    base = ROOT / 'artifacts/failure-completion-20261127'
    target = Path('D:/BioPack/failure-completion-20261127')
    evidence = target / 'evidence-02'; evidence.mkdir(exist_ok=False)
    require(read_json(base / 'portable-delivery-02/report.json')['status'] == 'passed', 'E_DELIVERY', 'Delivery incomplete')
    selected = ['summary-01/acceptance.json', 'full-replay-01/report.json', 'portable-delivery-02/report.json',
        'method-library-api-01.json', 'multivi-update-trace-01/report.json', 'pycistopic-progress-trace-01/report.json',
        'controller-interruption-01/receipt.json', 'container-deadline-runtime-01/report.json',
        'recovery-delivery-tests.xml', 'container-deadline-tests.xml', 'finalization-first-failure.json', 'image-read-recheck-01.json']
    for relative in selected:
        dest = evidence / relative; dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(base / relative, dest)
    shutil.copyfile(ROOT / 'docs/failure-completion-20261127.md', target / 'PLAN-AND-RESULTS.md')
    (target / 'README.md').write_text('''# BioPack 2026-11-27 失败补验交付

limma 3.62.2 与 scPred 1.9.2 的新开发补验通过。两个完整输入分别在 Docker、SingularityCE helper 上执行，8次结果符合冻结原方法；各增加一次独立 Linux/Docker 启动器分析，也通过原方法比较。原正式比较不改，未新增保留集成功声明。

- `portable-recovered-01/limma_voom/`：limma–voom 标准包、Docker归档、原生SIF、启动器、版本清单、校验值。
- `portable-recovered-01/scpred/`：scPred 对应完整包。
- `examples-01/`：四个字节相同的完整公开请求与输入，使用方法见目录内 README。
- `evidence-02/`：本轮分层验收、失败/中断与真实超时检查记录。
- `PLAN-AND-RESULTS.md`：当前结果、剩余问题及下一阶段实施路径。
- `recovery-supplement-02.zip`：新增实验代码、保护测试、计划与选定证据。与已有0.8.1源项目配合使用；不是重建过的wheel或完整源码替代包。

分析时不需要大模型、控制端凭据或联网。目标机需要 Python 3.11+ 和所选容器运行时。直接 Apptainer 与真实 HPC 迁移尚未验证；SingularityCE 证据来自普通用户、断网的 Linux Docker helper。源码/旧wheel发布物保持原样。

从本目录使用完整示例：

```bash
python3 portable-recovered-01/limma_voom/run.py --request examples-01/limma_voom/1/request.json --output results/limma --runtime docker
python3 portable-recovered-01/scpred/run.py --request examples-01/scpred/1/request.json --output results/scpred --runtime docker
```

将 runtime 改为 singularity 可调用包内SIF；新目标机仍需验证其运行限制。输出目录必须是新的。MultiVI、pycisTopic尚未形成新的完整接受结果。人工对照和独立来源复核仍为0。同卷硬链接不是独立备份。
''', encoding='utf8')
    code_names = ['failure_completion_20261127.py', 'experiment_onboarding_recovery.py', 'experiment_supervisor_recovery.py',
        'failure_diagnostics_20261127.py', 'multivi_update_trace.py', 'pycistopic_progress_trace.py',
        'recover_interrupted_diagnostic_20261127.py', 'failure_delivery_queue_20261127.py',
        'failure_delivery_queue_20261127_v2.py', 'failure_recovery_delivery.py', 'failure_recovery_examples.py',
        'summarize_failure_completion_20261127.py', 'bounded_native_container.py', 'check_container_deadline_20261127.py',
        'pycistopic_stage_trace.py', 'pycistopic_bounded_diagnostic.py', Path(__file__).name,
        'tests/test_failure_recovery_delivery.py', 'tests/test_bounded_native_container.py']
    archive = target / 'recovery-supplement-02.zip'
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as z:
        for name in code_names:
            z.write(ROOT / 'evaluation' / name, 'evaluation/' + name)
        z.write(ROOT / 'docs/failure-completion-20261127.md', 'docs/failure-completion-20261127.md')
        for p in evidence.rglob('*'):
            if p.is_file(): z.write(p, 'evidence/' + p.relative_to(evidence).as_posix())
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None, 'E_ARCHIVE', 'Addendum CRC check failed')
        names = z.namelist()
        require(all(not any(part in ('connection.json', '.env', 'bundles.json', 'registry-before.json') for part in Path(name).parts)
                    for name in names), 'E_EXPORT', 'Operator state must not be exported')
    bundles = []
    for path in sorted((target / 'portable-recovered-01').glob('*/bundle.json')):
        bundle = read_json(path)
        checked = {str(Path(r['path']).resolve()): r for r in read_json(base / 'image-read-recheck-01.json')['runs']}
        for name, expected in read_json(path.parent / 'checksums.json').items():
            item = path.parent / name
            if name in ('image.docker.tar', 'image.sif'):
                prior = checked[str(item.resolve())]
                require(prior['sha256'] == expected and item.stat().st_size == prior['bytes'], 'E_CHECKSUM', 'Fresh image read disagrees')
            else:
                require(sha256(item) == expected, 'E_CHECKSUM', 'Delivery file changed: ' + name)
        bundles.append(dict(path=path.relative_to(target).as_posix(), sha256=sha256(path), image_id=bundle['image_id'],
                            contract_id=bundle['contract_id'], validation=bundle['validation']))
    record = dict(status='passed', bundles=bundles, source_addendum=dict(path=archive.name, sha256=sha256(archive),
        bytes=archive.stat().st_size, files=len(names)), examples_index_sha256=sha256(target / 'examples-01/index.json'),
        prior_release_unchanged=True, archive_scope='Explicit allowlist; no credentials, operator registries, task databases or virtual environments')
    write_json(target / 'delivery-index.json', record)
    write_json(target / 'checksums.json', {p.relative_to(target).as_posix(): sha256(p)
        for p in [target / 'README.md', target / 'PLAN-AND-RESULTS.md', target / 'delivery-index.json', archive,
                  *[p for p in evidence.rglob('*') if p.is_file()]]})
    write_json(base / 'final-delivery.json', dict(record, root=str(target)))
    print(str(target / 'README.md'))


if __name__ == '__main__': main()

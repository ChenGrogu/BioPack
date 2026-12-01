"""Create a separate portable delivery from completed, independently checked evidence."""
from pathlib import Path
from datetime import datetime, timezone
import copy
import os
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / '.development/gpb-0.8.4rc9'
sys.path.insert(0, str(CORE))
os.environ['BIOPACK_ROOT'] = str(CORE)
from biopack.common import read_json, write_json, sha256, require
from biopack.packaging.delivery import prepare_delivery


def main():
    attempt = Path('D:/BioPack/gpb-capability-study-20261129/squidpy-attempt-03')
    report = read_json(attempt / 'report.json')
    require(report['status'] == 'passed_complete_workflow', 'E_EVIDENCE', 'Independent analysis is incomplete')
    comparisons = [r for r in report['runs'] if r['stage'] in ('docker_fidelity', 'singularity_fidelity')]
    require(len(comparisons) == 4 and all(r['status'] == 'passed' for r in comparisons), 'E_EVIDENCE', 'Four comparisons required')
    original = Path(report['bundle'])
    require(sha256(original) == report['bundle_sha256'], 'E_CHECKSUM', 'Original bundle changed')
    bundle = copy.deepcopy(read_json(original))
    out = Path('D:/BioPack/gpb-capability-study-20261129/portable-squidpy-01')
    out.mkdir(exist_ok=False)
    for kind in ('docker_archive', 'sif'):
        artifact = bundle['artifacts'][kind]
        source = original.parent / artifact['path']
        require(sha256(source) == artifact['sha256'], 'E_CHECKSUM', 'Image changed')
        shutil.copyfile(source, out / artifact['path'])
    for name in ('software-inventory.json', 'execution-plan.json', 'input-preflight.json', 'interface.json'):
        require((original.parent / name).is_file(), 'E_DELIVERY', 'Missing delivery metadata: ' + name)
        shutil.copyfile(original.parent / name, out / name)
    if (original.parent / 'assets').exists():
        shutil.copytree(original.parent / 'assets', out / 'assets')
    evidence = out / 'evidence'
    evidence.mkdir()
    sources = {
        'analysis-report.json': attempt / 'report.json',
        'original-bundle.json': original,
        'packaging-state.json': attempt / 'package/state.json',
        'model-usage.json': attempt / 'package/model/usage.json',
        'reference.py': ROOT / 'evaluation/gpb_capability_squidpy_reference.py',
        'comparator.py': ROOT / 'evaluation/gpb_capability_squidpy_compare.py',
    }
    for p in attempt.glob('*.comparison.json'):
        sources[p.name] = p
    for p in attempt.glob('original-*.log'):
        sources[p.name] = p
    case = ROOT / 'artifacts/gpb-capability-execution-20261129/squidpy-selection-02'
    for name in ('lock.json', 'dependency-resolution.json', 'interfaces.json'):
        sources[name] = case / name
    for name, p in sources.items():
        shutil.copyfile(p, evidence / name)
    # Preserve every generated attempt and its repair code, rather than only the winning adapter.
    for p in (original.parent).glob('attempt-*'):
        target = evidence / p.name
        target.mkdir()
        if (p / 'build.log').exists():
            shutil.copyfile(p / 'build.log', target / 'build.log')
        for name in ('generated.json', 'generated_adapter.py', 'Dockerfile'):
            if (p / 'context' / name).exists():
                shutil.copyfile(p / 'context' / name, target / name)
    for i, rp in enumerate(read_json(case / 'lock.json')['requests']):
        rp = Path(rp)
        target = out / 'examples' / str(i)
        target.mkdir(parents=True)
        shutil.copyfile(rp, target / 'request.json')
        for desc in read_json(rp)['inputs'].values():
            rel = Path(desc['path'])
            require(not rel.is_absolute() and '..' not in rel.parts, 'E_PATH', 'Input must be portable')
            src = rp.parent / rel
            require(sha256(src) == desc['sha256'], 'E_CHECKSUM', 'Input changed')
            dst = target / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    bundle['bundle_version'] = '1.0.1-development-validated'
    bundle['validation'].update(scientific_fidelity='passed', singularity='passed', apptainer='not_run',
        standalone_launcher='not_run', data_kind='two_complete_public_spatial_sections',
        runtime_scope='Docker and nonroot offline native SingularityCE helper; direct HPC not_run')
    bundle['artifacts']['sif']['execution']['singularity'] = 'passed'
    bundle['development_evidence'] = {
        'parent_bundle_sha256': sha256(original), 'analysis_report': 'evidence/analysis-report.json',
        'analysis_report_sha256': sha256(attempt / 'report.json'),
        'first_pass_automatic_success': False,
        'dependency_intervention': 'Developer-qualified dependency pins following retained resolution failures; later compatibility repairs generated within the recorded attempt. Original scientific algorithms unchanged.',
        'new_builds_during_assembly': 0, 'new_analyses_during_assembly': 0,
        'assembled_utc': datetime.now(timezone.utc).isoformat(),
    }
    write_json(out / 'bundle.json', bundle)
    prepare_delivery(out / 'bundle.json')
    (out / 'WORKFLOW.md').write_text('''# Squidpy 1.6.5：空间邻域统计

同一个方法包完成网格空间邻域构建和给定群体标签的邻域富集。
输入为包含实测空间坐标、位置 ID、样本身份及已提供群体标签的 h5ad；这里 X 存放坐标，不代表基因表达。
输出 enrichment.tsv 保存原方法邻接计数和 z 分数；graph.h5ad 保存原位置顺序、坐标及稀疏邻接/距离矩阵。
零置换方差的非有限分数按接口写为空值，不虚构 p 值。

两份完整公开 Visium 切片分别有 2,688 和 2,800 个位置。Docker 与断网、非 root SingularityCE helper 的四份结果均通过独立原调用比较。
已记录依赖准备介入、自动兼容修复及失败；不是首次全自动成功。便携启动器的单独分析、Apptainer 和直接 HPC 仍为 not_run。

将整个目录复制到具有 Python 3.11+ 和对应运行时的 Linux 机器，在本目录运行：

```bash
python3 run.py --request examples/0/request.json --runtime docker --output results/docker-0
python3 run.py --request examples/0/request.json --runtime singularity --output results/sif-0
```

请求和输入保持相同，输出目录在命令行指定。分析期间不调用大模型，不需要联网。实际运行权限与资源限制见 README.md 和 bundle.json。
''', encoding='utf8')
    write_json(out / 'checksums.json', {p.relative_to(out).as_posix(): sha256(p) for p in out.rglob('*') if p.is_file()})
    write_json(ROOT / 'artifacts/gpb-capability-execution-20261129/squidpy-portable-01.json', {
        'status': 'assembled_verified_not_standalone_executed', 'bundle': str(out / 'bundle.json'),
        'bundle_sha256': sha256(out / 'bundle.json'), 'checksums_sha256': sha256(out / 'checksums.json'),
        'original_bundle_sha256': sha256(original), 'new_analyses': 0, 'new_builds': 0,
    })
    print(out)


if __name__ == '__main__':
    main()

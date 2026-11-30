"""Register measured paper trials and copy their accepted, byte-identical inputs.

This is explicit developer delivery curation, not an automatic agent success.
No model-generated adapter, acceptance rule, or existing run is modified.
"""
from pathlib import Path
import shutil
from biopack.common import read_json, write_json, sha256, contract, require
from biopack.registry import register_bundle
from biopack.packaging.delivery import prepare_delivery
from biopack.web.store import Store
from biopack.web.library import entry_id, examples
from biopack.method_docs import source_identity, method_id

BASE = Path('D:/BioPack/paper-knowledge-20261124')
TRIALS = ['analysis-trial-7-qc', 'analysis-trial-8-normalization',
          'wet_dry-trial-6-qc', 'wet_dry-trial-8-normalization']


def attach_evidence(path):
    """Make small provenance/verification records downloadable with this bundle."""
    trial = path.parents[2]
    dest = path.parent / 'evidence'
    dest.mkdir(exist_ok=True)
    sources = [BASE / 'data/provenance.json', BASE / 'trial-protocol.json', BASE / 'host-repair.json']
    sources += sorted(trial.glob('verification*.json')) + sorted(trial.glob('upstream-source-check*.json'))
    sources += sorted(trial.glob('verification*/*/reference-*.json'))
    delivery = read_json(path.parent / 'delivery.json')
    require(delivery['bundle_sha256'] == sha256(path), 'E_CHECKSUM', 'Delivery does not bind this bundle')
    attached = []
    for source in sources:
        name = source.name if source.parent in (BASE, trial, BASE / 'data') else source.parents[1].name + '-' + source.name
        target = dest / name
        shutil.copyfile(source, target)
        attached.append({'role': 'verification_evidence', 'path': target.relative_to(path.parent).as_posix(), 'sha256': sha256(target)})
    delivery['files'] = list({r['path']: r for r in delivery['files'] + attached}.values())
    write_json(path.parent / 'delivery.json', delivery)


def main():
    store = Store('D:/BioPack/web-console')
    metadata = store.library_metadata()
    rows = []
    identities = set()
    for trial in TRIALS:
        folder = BASE / trial
        path = next(folder.glob('methods/*/bundle.json'))
        bundle = read_json(path)
        key = bundle['tool']['tool_id']
        state = read_json(folder / 'state.json')['capabilities'][key]
        tests = next(a for a in state['attempts'] if a.get('status') == 'passed')['tests']
        copied = []
        dest = path.parent / 'validation-inputs'
        dest.mkdir(exist_ok=True)
        for test in tests:
            request = Path(test['request'])
            require(sha256(request) == test['request_sha256'], 'E_CHECKSUM', 'Accepted request changed')
            files = [request]
            for descriptor in read_json(request)['inputs'].values():
                for field in ('path', 'index'):
                    if field in descriptor:
                        relative = Path(descriptor[field])
                        require(not relative.is_absolute() and '..' not in relative.parts, 'E_PATH', 'Example path escapes delivery')
                        files.append(request.parent / relative)
            for source in files:
                target = dest / source.relative_to(request.parent)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                require(sha256(source) == sha256(target), 'E_CHECKSUM', 'Example copy changed')
                copied.append({'path': target.relative_to(path.parent).as_posix(), 'sha256': sha256(target)})
        shutil.copyfile(BASE / 'data/provenance.json', dest / 'provenance.json')
        if not (path.parent / 'interface.json').exists():
            write_json(path.parent / 'interface.json', contract(bundle['contract_id']))
        bundle['validation']['host_context'] = {
            'status': 'blocked', 'code': 'E_RUNTIME_HOST',
            'evidence': str(BASE / 'host-repair.json'),
            'scope': 'Remaining reference/SIF tests; preserved passed Docker analyses are historical observations',
        }
        bundle['artifacts']['sif']['execution'] = {r: bundle['validation'][r] for r in ('apptainer', 'singularity')}
        write_json(path, bundle)
        delivery = prepare_delivery(path)
        delivery['validation_inputs'] = list({r['path']: r for r in copied}.values())
        delivery['input_provenance'] = {'path': 'validation-inputs/provenance.json', 'sha256': sha256(dest / 'provenance.json')}
        delivery['curation'] = 'Developer copied accepted inputs and registered existing immutable images; not model-generated or fresh automatic success'
        write_json(path.parent / 'delivery.json', delivery)
        attach_evidence(path)
        kind = 'qc' if bundle['contract_id'].startswith('cell_qc/') else 'normalize'
        version = bundle['installed_versions']['installed_versions']['scanpy']
        with (path.parent / 'README.md').open('a', encoding='utf8') as stream:
            stream.write(f'''\n## 本轮论文试验与可运行小数据\n\nScanpy {version}；两份真实 PBMC 子集的 Docker 分析通过。这里只验证 counts QC 或明确 target_sum=10000 的归一化，不代表复现原论文完整流程。\n\n```bash\npython3 run.py --request validation-inputs/{kind}-a.json --output results/docker-a --runtime docker\npython3 run.py --request validation-inputs/{kind}-b.json --output results/docker-b --runtime docker\npython3 run.py --request validation-inputs/{kind}-a.json --output results/apptainer-a --runtime apptainer\npython3 run.py --request validation-inputs/{kind}-a.json --output results/singularity-a --runtime singularity\n```\n\n后两条是补验命令；以 bundle.json 的各运行时状态为准。当前 Windows Docker/WSL 数据盘只读故障导致本机剩余验收阻塞。SIF 已实际生成，文件存在不等于两个输入都运行通过。Linux 目标需要对应运行时、Python 3.11+ 和所需 namespace 权限。\n\nQC 输出指标及保留掩码；归一化默认处理自己的完整输入，不会自动应用另一个请求的 QC 掩码。两者不是隐式串联的完整过滤流程。\n''')
        registration = register_bundle(path)
        identity = source_identity(bundle['tool']['source'])
        identities.add(identity)
        entry = entry_id(bundle)
        if entry not in metadata:
            store.organize(entry, {'title': f'Scanpy {version} · {"counts 质控" if kind == "qc" else "归一化"}',
                'collection': '应用论文版本验证', 'tags': [f'Scanpy {version}', 'CPU', '离线'],
                'notes': 'Docker 两输入通过。SIF/原方法对照分别见验证状态；剩余检查受宿主数据盘故障阻塞。', 'favorite': False, 'archived': False})
        require(len(examples(path, bundle)) == 2, 'E_DELIVERY', 'Two accepted local examples must be discoverable')
        rows.append({'bundle': str(path), 'tool_id': key, 'paper_scanpy_version': version,
                     'registration': registration, 'examples': 2})
    require(len(identities) == 1, 'E_DELIVERY', 'These versions must share one method identity')
    identity = identities.pop()
    key = method_id(identity)
    record = {'method_id': key, 'identity': identity, 'name': 'Scanpy',
        'commit': '1.9.1: 2e98705347ea484c36caa9ba10de1987b09081bf; 1.9.6: 1083b3612959674ef4d0a2474716d21849afe6fe',
        'priority_goal': '按论文版本运行 RNA counts 质控或归一化；保留其他主流流程的文档边界',
        'capabilities': [], 'state': {},
        'api': {'functions': [], 'truncated': True, 'coverage': 'Two exercised preprocessing contracts; other Scanpy workflows are documentation only'},
        'usages': [{'usage_id': 'rna-counts-preparation', 'name': 'RNA counts 质控与归一化',
            'goal': '两种前处理用法在同一个方法工作区选择；本轮没有自动串联 QC 过滤。',
            'input_summary': 'h5ad 的指定 counts 层；实测 RNA 非负整数计数、唯一细胞/基因 ID、显式尺度声明。',
            'output_summary': 'QC：逐细胞总 counts、检测基因数与保留掩码；归一化：明确目标总量的 log1p 表达与变换记录。',
            'capability_ids': [r['tool_id'] for r in rows],
            'modes': ['Scanpy 1.9.1（肺腺癌论文）', 'Scanpy 1.9.6（类器官论文）', 'counts QC', 'target_sum=10000 + log1p'],
            'steps': ['按论文版本与需求选择下方已封装能力；优先查看各运行时验证状态。',
                      '下载示例，核实 counts 层与语义；用户数据不能仅按 h5ad 扩展名推断为计数。',
                      '使用统一请求和外部运行时选择；结果目录必须为空。',
                      '将 QC 掩码用于后续分析时需要显式过滤并产生新的输入与来源记录。'],
            'execution_notes': '4 Docker archives and 4 native SIFs built. Remaining native tests blocked by host I/O. No whole-paper reproduction.',
            'source_ids': [], 'evidence': [{'file': str(BASE / 'trial-protocol.json'), 'supports': 'Frozen scope and independent reference criteria'}]}],
        'manual_intervention': 'Developer curated guide from actual measured deliveries and source review; not automatic full-method discovery'}
    write_json(store.root / 'method-manuals' / (key + '.json'), record)
    if 'method:' + key not in metadata:
        store.organize('method:' + key, {'title': 'Scanpy · 论文版本环境', 'collection': '应用论文版本验证',
            'tags': ['Scanpy 1.9.1', 'Scanpy 1.9.6', 'CPU', '离线'],
            'notes': '论文版本分别冻结。4 个功能交付包的 8 次 Docker 小数据分析通过；SIF 后续验收因 Docker/WSL 数据盘 I/O 故障未完成。完整论文分析尚未复现。',
            'favorite': False, 'archived': False, 'preferred_tool': rows[0]['tool_id'], 'preferred_usage': 'rna-counts-preparation'})
    write_json(BASE / 'library-delivery.json', {'status': 'passed', 'method_id': key, 'method_identity': identity, 'bundles': rows,
        'scope': 'Library registration, copied accepted inputs and archive checksums; scientific/runtime status remains separate'})
    print({'registered': len(rows), 'method_id': key})


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['--evidence-only']:
        for trial in TRIALS:
            attach_evidence(next((BASE / trial).glob('methods/*/bundle.json')))
        print({'evidence_attached': len(TRIALS), 'image_files_unchanged': True})
    else:
        main()

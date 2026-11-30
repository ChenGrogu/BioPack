"""Copy complete accepted public inputs without changing request bytes."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from evaluation.formal_library_delivery import link_or_copy


def main():
    root = ROOT / 'artifacts/failure-completion-20261127'
    report = read_json(root / 'portable-delivery-02/report.json')
    require(report['status'] not in ('running', 'waiting_for_diagnostics'), 'E_ACTIVE', 'Delivery still running')
    lock = read_json(root / 'full-replay-01/lock.json')
    out = Path('D:/BioPack/failure-completion-20261127/examples-01'); out.mkdir(parents=True, exist_ok=False)
    rows = []
    for delivered in report['runs']:
        if delivered['status'] != 'passed': continue
        case = next(c for c in lock['cases'] if c['id'] == delivered['case'])
        for number, source in enumerate(case['requests'], 1):
            source = Path(source); req = read_json(source)
            dest = out / case['id'] / str(number); dest.mkdir(parents=True)
            files = []
            for role, desc in req['inputs'].items():
                relative = Path(desc['path'])
                require(not relative.is_absolute() and '\\' not in desc['path'], 'E_PATH', 'Expected portable Linux paths')
                src = (source.parent / relative).resolve(); target = (dest / relative).resolve()
                require(src.is_relative_to(source.parent.resolve()) and target.is_relative_to(dest.resolve()),
                        'E_PATH', 'Input escapes example directory')
                require(sha256(src) == desc['sha256'], 'E_CHECKSUM', 'Accepted input changed')
                storage = link_or_copy(src, target)
                files.append(dict(role=role, path=target.relative_to(out).as_posix(), sha256=sha256(target),
                                  bytes=target.stat().st_size, storage=storage))
            storage = link_or_copy(source, dest / 'request.json')
            rows.append(dict(case=case['id'], input_number=number, request=(dest / 'request.json').relative_to(out).as_posix(),
                request_sha256=sha256(source), original_request=str(source), files=files,
                bundle=delivered['bundle'], bundle_sha256=delivered['bundle_sha256'],
                storage=storage, new_scientific_fits=0, example_copy_execution='not_run_content_identity_checked'))
    write_json(out / 'index.json', dict(status='passed_complete_input_copy_checks', examples=rows,
        new_scientific_fits=0, same_volume_hardlinks_are_not_backup=True,
        scope='Byte-identical requests and full inputs from accepted development trials; copied location not a new analysis'))
    lines = ['# 完整公开数据示例', '',
        '这些请求和输入与本轮接受的补验逐字节一致。复制目录已核对校验值，没有把复制当成新的科学分析。',
        '在 Linux 上从本目录执行；输出目录必须是新的。SingularityCE helper 已实测，直接 HPC 和 Apptainer 尚未验证。', '']
    for case in sorted({row['case'] for row in rows}):
        lines += [f'## {case}', '', '```bash',
            f'python3 ../portable-recovered-01/{case}/run.py --request {case}/1/request.json --output results/{case}-docker --runtime docker',
            f'python3 ../portable-recovered-01/{case}/run.py --request {case}/1/request.json --output results/{case}-sif --runtime singularity',
            '```', '']
    (out / 'README.md').write_text('\n'.join(lines), encoding='utf8')
    write_json(out / 'checksums.json', {p.relative_to(out).as_posix(): sha256(p) for p in out.rglob('*') if p.is_file()})
    print(str(out / 'index.json'))


if __name__ == '__main__': main()

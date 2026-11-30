"""Export source-only review packets without model predictions or draft labels.

The coordinator keeps the completed classification run separately. Reviewers
first record their own source-grounded labels; adjudication happens afterwards.
This prepares materials, never reviewer identities, decisions or measurements.
"""
import argparse
from pathlib import Path, PurePosixPath
import shutil
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json, write_json, sha256, require
from biopack.study import verify_files


def safe_relative(value):
    p = PurePosixPath(value.replace('\\', '/'))
    require(not p.is_absolute() and '..' not in p.parts and ':' not in value,
            'E_PATH', 'Source path must stay inside the review packet')
    return p


def prepare(lock_path, destination):
    lock_path, destination = Path(lock_path), Path(destination)
    lock = read_json(lock_path)
    verify_files(lock['files'])
    require(not destination.exists(), 'E_OUTPUT_EXISTS', 'Review packet is immutable')
    destination.mkdir(parents=True)
    rows = []
    for index, case in enumerate(lock['cases'], 1):
        # Numeric review IDs avoid disclosing the developer's category through
        # identifiers such as missing_private_checkpoint or out_of_scope.
        review_id = f'case-{index:02d}'
        folder = destination / review_id
        folder.mkdir()
        public_sources = []
        for source in read_json(case['source_report'])['sources']:
            sid = source['source_id']
            require('/' not in sid and '\\' not in sid and ':' not in sid and sid not in ('.', '..'),
                    'E_PATH', 'Unsafe source identity')
            origin = Path(source['source_dir']).resolve()
            public = {k: source[k] for k in ('source_id', 'kind', 'original', 'commit', 'requested_revision', 'snapshot_sha256') if k in source}
            public['files'] = []
            for item in source['files']:
                relative = safe_relative(item['path'])
                src = (origin / str(relative)).resolve()
                require(src.is_relative_to(origin), 'E_PATH', 'Source escaped its pinned root')
                require(sha256(src) == item['sha256'], 'E_CHECKSUM', 'Review source differs from frozen version')
                dst = folder / 'sources' / sid / str(relative)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
                public['files'].append(dict(path=dst.relative_to(folder).as_posix(), sha256=sha256(dst)))
            public_sources.append(public)
        public_case = dict(review_id=review_id, goal=case['goal'], target=lock['target'], sources=public_sources,
                           task='Identify mainstream callable workflows, scope, compatible input/output prerequisites and missing information from pinned source evidence. No code execution is needed.')
        write_json(folder / 'case.json', public_case)
        write_json(folder / 'review.json', dict(review_id=review_id, reviewer_id=None, reviewed_at_utc=None,
            status='not_run', workflows=[], evidence=[], ambiguities=[], notes=None))
        rows.append(dict(review_id=review_id, case=str(Path(review_id) / 'case.json'), review=str(Path(review_id) / 'review.json')))
    (destination / 'README.md').write_text('''# 独立来源与接口复核

本包只含冻结需求和官方来源快照，不含模型预测、开发者预期标签或打分。
请逐例填写 review.json，并为结论提供文件和原文位置。工作流按方法的主流用法组织，不逐函数拆分。
当前范围是 scRNA/snRNA、scATAC、RNA+ATAC、空间 RNA/ATAC、bulk RNA 和 bulk ATAC。
先判断用户优先目标，再分别记录仓库其他主流功能的范围；不要因无关功能影响优先目标的判断。
模式不明、资产缺少和接口未实现可同时存在；有条件的匹配不等于输入已验证或方法已运行。
review.json 的 workflow 建议字段：目标、入口、模态、尺度、统计单位、输出含义、资产前提、范围与证据。
待独立标注完成后，协调者才提供模型预测和开发者标签，保存分歧及裁决过程。
不要回填虚构审阅者、日期、耗时或决定；当前全部审阅状态为 not_run。
''', encoding='utf8')
    files = {p.relative_to(destination).as_posix(): sha256(p) for p in destination.rglob('*') if p.is_file()}
    manifest = dict(status='prepared_pending_real_reviewers', lock_sha256=sha256(lock_path), cases=rows,
                    files=files, model_predictions_included=False, developer_labels_included=False,
                    operator_measurements=None, driver_sha256=sha256(__file__))
    write_json(destination / 'manifest.json', manifest)
    return dict(status=manifest['status'], cases=len(rows), manifest=str(destination / 'manifest.json'))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--lock', type=Path, required=True); p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); print(prepare(a.lock, a.output))

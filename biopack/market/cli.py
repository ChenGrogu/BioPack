"""Local installation catalogue commands, separate from validated tools."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time
from .oci import Store, write_json, read_json


def status(root, *, plan_record=None, attempt_records=None):
    from . import scope
    root=Path(root)
    spec=scope.load(root)
    records=attempt_records if attempt_records is not None else [read_json(p) for p in (root/'installations').glob('*/*/attempt.json')]
    current={}
    for row in sorted(records,key=lambda r:r['started']):current[row.get('environment_id') or row['software_id']]=row
    seen_software={r['software_id'] for r in current.values()}
    plan_path=root/'install-plan.json'
    plan=plan_record if plan_record is not None else (read_json(plan_path) if plan_path.exists() else {'software':[],'unresolved':[]})
    return {**({'active_scope':scope.progress(root,spec)} if spec else {}),
        'attempts':len(records),'current_software_status':dict(Counter(r['status'] for r in current.values())),
        'catalogue_records':plan.get('catalogue_records'),'software_candidates':len(plan['software']),
        'not_attempted_software':sum(s['software_id'] not in seen_software for s in plan['software']),
        'unique_software_attempted':len(seen_software),
        'environment_variants':len(current),
        'gpu_execution_status':dict(Counter(r.get('gpu_execution','not_run') for r in current.values() if r.get('gpu_requested'))),
        'unresolved_source_records':len(plan['unresolved']),
        'scientific_analysis_status':dict(Counter(r['scientific_analysis'] for r in current.values())),
        'oci':Store(root/'oci-store').statistics(),'installations':list(current.values()),
        'stopped_before_next_job':(root/'STOP').exists()}


def main(argv=None):
    p=argparse.ArgumentParser(prog='biopack market')
    p.add_argument('--root',required=True,help='Independent campaign directory, e.g. D:/BioPack/method-market-20261211')
    s=p.add_subparsers(dest='action',required=True)
    s.add_parser('plan');s.add_parser('status');s.add_parser('stop');s.add_parser('resume');s.add_parser('assets')
    s.add_parser('gpu-plan')
    s.add_parser('selection',help='Show the active image target and previously installed variants')
    gpu=s.add_parser('gpu-build');gpu.add_argument('--bases',required=True);gpu.add_argument('--retry',action='store_true')
    export=s.add_parser('export');export.add_argument('--reference',required=True);export.add_argument('--output',required=True)
    build=s.add_parser('build');build.add_argument('--bases',required=True,help='JSON mapping Python series to prepared shared image tags')
    build.add_argument('--retry',action='store_true',help='Create new attempts after recorded failures; never overwrite them')
    args=p.parse_args(argv);root=Path(args.root)
    try:
        if args.action=='plan':
            from .install import plan
            result=plan(root)
        elif args.action=='status':result=status(root)
        elif args.action=='selection':
            from . import scope
            spec=scope.load(root)
            result=scope.progress(root,spec) if spec else {'name':None,'selection':'full_catalogue'}
        elif args.action=='gpu-plan':
            from .gpu import plan
            result=plan(root)
        elif args.action=='gpu-build':
            from .gpu import batch
            batch(root,json.loads(Path(args.bases).read_text(encoding='utf8')),retry=args.retry);result=status(root)
        elif args.action=='assets':
            from .assets import index
            result=index(root)
        elif args.action=='export':result=Store(root/'oci-store').export_archive(args.reference,args.output)
        elif args.action=='build':
            from .install import batch
            batch(root,json.loads(Path(args.bases).read_text(encoding='utf8')),retry=args.retry);result=status(root)
        elif args.action=='stop':
            write_json(root/'STOP',{'requested':time.time(),'behavior':'finish current immutable attempt; do not start the next job'})
            result={'status':'stopping_after_current_attempt'}
        else:
            from .runtime_guard import configuration,RuntimeUnavailable
            guard=configuration()
            if guard and (Path(guard['state_dir'])/'BLOCKED.json').exists():
                raise RuntimeUnavailable('Runtime incident remains open; qualify the recovered runtime before resuming. STOP was retained.')
            if (root/'STOP').exists():
                target=root/'stop-history'/f'{time.time_ns()}.json';target.parent.mkdir(parents=True,exist_ok=True)
                (root/'STOP').replace(target)
            result={'status':'ready_to_resume','instruction':'Run build again; completed/running attempts are not resubmitted without explicit recovery.'}
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except Exception as exc:
        print(json.dumps({'status':'failed','reason':str(exc)},ensure_ascii=False));return 1


if __name__=='__main__':sys.exit(main())

"""Each job gets a separate process; untrusted adapters still run only in containers."""
import sys
import os
import traceback
from pathlib import Path
from biopack.common import read_json, write_json


def main(folder):
    folder = Path(folder).resolve()
    from biopack.web.queue import record_worker
    record_worker(folder, os.getpid())
    job = read_json(folder / 'job.json')
    try:
        if job['mode'] in ('package','classify','environment','workbench_plan','benchmark_plan') and job.get('model_credential_id'):
            import yaml
            from biopack.web.model_settings import ModelSettings
            config=yaml.safe_load((folder/'agent.yaml').read_text(encoding='utf-8'))
            os.environ['BIOPACK_JOB_MODEL_API_KEY']=ModelSettings(folder.parent.parent,{}).read_key(job['model_credential_id'],config['model']['base_url'])
        if job['mode']=='benchmark_plan':
            from biopack.web.benchmark_studies import plan_interface
            result=plan_interface(folder)
        elif job['mode']=='workbench_plan':
            from biopack.workbench.planner import plan
            result=plan(folder)
        elif job['mode']=='workbench_check':
            from biopack.workbench.planner import check_inputs
            result=check_inputs(folder,job)
        elif job['mode'] == 'run':
            if job.get('bundle'):
                from biopack.packaging.controller import run_bundle
                from biopack.common import require,sha256
                require(sha256(job['bundle'])==job['bundle_sha256'],'E_CHECKSUM','Selected bundle changed after submission')
                result=run_bundle(job['bundle'],job['request'],folder/'output',job['runtime'],job.get('runtime_helper'))
            else:
                from biopack.execution import run
                result = run(job['tool_id'], job['request'], folder / 'output', job['runtime'], runtime_helper=job.get('runtime_helper'))
        elif job['mode'] == 'workflow':
            from biopack.workflow import workflow
            from biopack.common import require, sha256
            require(sha256(job['manifest']) == job['manifest_sha256'], 'E_CHECKSUM', 'Workflow manifest changed after submission')
            result = workflow(job['manifest'], folder / 'output', job['runtime'], job.get('runtime_helper'))
            result['success_scope'] = job['workflow_scope']
        elif job['mode'] == 'environment':
            from biopack.packaging.native_environment import package_native
            result=package_native(folder/'sources.yaml',folder/'output',job['goal'],folder/'agent.yaml')
        elif job['mode'] == 'classify':
            from biopack.packaging.controller import classify_only
            result = classify_only(folder / 'sources.yaml', folder / 'output', job['goal'], folder / 'agent.yaml')
            matches = sum(c['status'] == 'matched' for c in result['capabilities'])
            result['status'] = 'passed' if matches and matches == len(result['capabilities']) else 'partial' if matches else 'blocked'
            result['success_scope'] = 'Classification only; no image built or tested'
        else:
            from biopack.packaging.controller import package
            result = package(folder / 'sources.yaml', folder / 'output', job['goal'], folder / 'agent.yaml')
        write_json(folder / 'completion.json', result)
        return 0
    except Exception as exc:
        traceback.print_exc()
        write_json(folder / 'completion.json', {'status': 'blocked' if getattr(exc,'code','')=='E_RUNTIME_HOST' else 'failed', 'error': {'code': getattr(exc, 'code', 'E_JOB'), 'message': str(exc)}})
        return 1
    finally:
        if job.get('model_credential_id'):os.environ.pop('BIOPACK_JOB_MODEL_API_KEY',None)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))

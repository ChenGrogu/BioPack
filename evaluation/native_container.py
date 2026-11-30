"""Bounded evaluator containers, with ownership-checked timeout cleanup."""
import json
import uuid
from biopack import process
from biopack.common import require, BioPackError


def run(command, log, timeout, record):
    require(command[:2]==['docker','run'], 'E_REFERENCE', 'Expected explicit native container command')
    token=uuid.uuid4().hex; name='biopack-reference-'+token
    actual=command[:2]+['--name',name,'--label','biopack.reference.owner='+token]+command[2:]
    record.update(command=actual,container_name=name,owner_label=token,cleanup=None)
    try:
        return process.run(actual,stdout=log,stderr=process.STDOUT,timeout=timeout)
    except BaseException as original:
        try:
            inspect=process.run(['docker','inspect',name],capture_output=True,timeout=45)
            if inspect.returncode:
                record['cleanup']={'status':'not_found_or_unavailable','returncode':inspect.returncode}
            else:
                info=json.loads(inspect.stdout)[0]
                require(info.get('Config',{}).get('Labels',{}).get('biopack.reference.owner')==token,
                        'E_OWNERSHIP','Refuse to stop a container without this evaluator ownership label')
                stopped=process.run(['docker','stop','--time','10',name],capture_output=True,timeout=45)
                record['cleanup']={'status':'stop_requested' if stopped.returncode==0 else 'failed','returncode':stopped.returncode}
        except Exception as exc:
            record['cleanup']={'status':'failed','code':getattr(exc,'code','E_CLEANUP'),'error':str(exc)}
        if isinstance(original,process.TimeoutExpired):
            raise BioPackError('E_TIMEOUT',f'Native reference exceeded {timeout} seconds; cleanup={record["cleanup"]}') from original
        raise

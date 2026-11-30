"""Preserve closed native output files after the D-drive mount failure.

This is an explicit development intervention, not an automatic packaging success.
Never changes the native process, its inputs, parameters, or output location.
"""
import json
from pathlib import Path
import sys
from datetime import datetime, timezone
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import write_json, require

CID = 'b801c1004e3d2be0e2f5df0e146ccad58234f0b678937779a8f26940b2a2bd3d'
IMAGE = 'sha256:1aba694301b210152c11e2449f9319200bb893dd629a405fc0e53078c3f8e321'
CODE = r'''
import ctypes,hashlib,json,os,select,shutil,struct,time
from pathlib import Path
folders=list(Path('/tmp').glob('biopack-cgs-*'))
assert len(folders)==1, 'Ambiguous native workspace'
source=folders[0];dest=Path('/work/mount-failure-preservation-20261129')
dest.mkdir(exist_ok=False)
libc=ctypes.CDLL(None,use_errno=True)
watch=libc.inotify_init1(os.O_NONBLOCK|os.O_CLOEXEC)
assert watch>=0
assert libc.inotify_add_watch(watch,os.fsencode(source),0x100|0x8|0x80|0x400)>=0
wanted={'coordinates.npy','native.json'};opened={};saved={};deadline=time.monotonic()+7200
record={'status':'waiting','intervention':'File preservation after inaccessible D output mount; no algorithm changes',
 'automatic_packaging_success':False,'source':str(source),'files':saved}
def checkpoint():
 (dest/'receipt.json').write_text(json.dumps(record,indent=2))
def capture(name):
 stream=opened.pop(name,None)
 if stream is None:stream=(source/name).open('rb')
 with stream:
  assert os.fstat(stream.fileno()).st_size<100*1024**2,'Unexpected output size'
  stream.seek(0)
  with (dest/name).open('xb') as target:shutil.copyfileobj(stream,target)
 saved[name]={'sha256':hashlib.sha256((dest/name).read_bytes()).hexdigest(),'bytes':(dest/name).stat().st_size}
 checkpoint()
checkpoint()
try:
 while time.monotonic()<deadline and set(saved)!=wanted:
  if not select.select([watch],[],[],1)[0]:continue
  data=os.read(watch,65536);offset=0
  while offset<len(data):
   wd,mask,cookie,length=struct.unpack_from('iIII',data,offset);offset+=16
   name=data[offset:offset+length].split(b'\0')[0].decode();offset+=length
   if name in wanted and name not in saved:
    if mask&0x100:
     try:opened[name]=(source/name).open('rb')
     except FileNotFoundError:pass
    if mask&(0x8|0x80):capture(name)
   if mask&0x400 and set(saved)!=wanted:raise RuntimeError('Workspace removed before all outputs could be saved')
 record['status']='preserved_native_files' if set(saved)==wanted else 'deadline_without_complete_files'
except BaseException as exc:
 record.update(status='preservation_failed',error=repr(exc))
finally:
 for stream in opened.values():stream.close()
 os.close(watch);checkpoint();print(json.dumps(record),flush=True)
'''

def main():
    out=Path('artifacts/gpb-plan-review-20261129/workspace-preservation-01').resolve()
    out.mkdir(exist_ok=False)
    info=json.loads(process.check_output(['docker','inspect',CID],timeout=30))[0]
    require(info['Image']==IMAGE and info['State']['Running'],'E_OWNERSHIP','Active immutable trial container required')
    require(info['Config']['Labels'].get('biopack.console.job')=='experiment-5deba3350a964351a29d94d912426e87','E_OWNERSHIP','Unexpected trial owner')
    work=next(m['Source'] for m in info['Mounts'] if m['Destination']=='/work')
    record={'started_utc':datetime.now(timezone.utc).isoformat(),'status':'waiting','container':CID,
        'work_mount':work,'scientific_acceptance':'not_established','manual_development_intervention':True,
        'algorithm_or_parameters_changed':False,'reason':'D mount inaccessible from active container; preserve native files on existing E work mount',
        'timing_interpretation':'Concurrent file observation recorded; no uncontended timing claim'}
    write_json(out/'report.json',record)
    try:
        with (out/'log.txt').open('w',encoding='utf-8') as log:
            result=process.run(['docker','exec',CID,'python','-I','-c',CODE],stdout=log,stderr=process.STDOUT,timeout=7260)
        record.update(status='observer_finished' if result.returncode==0 else 'observer_failed',returncode=result.returncode)
    except Exception as exc:record.update(status='observer_failed',error=repr(exc))
    record['ended_utc']=datetime.now(timezone.utc).isoformat();write_json(out/'report.json',record)

if __name__=='__main__':main()

"""Public transport helper: no method implementation or hidden reference answers.

Distributed beside common/runtime and the exact public casepacks. Python stdlib
only on the operator host; scientific validation/execution stays in containers.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import sys
import tarfile
import time
import uuid

PACKET=Path(__file__).resolve().parent
sys.path.insert(0,str(PACKET/'common/runtime'))
from biopack import process
sys.path.insert(0,str(PACKET/'support'))
from public_transport import runtime_command, helper_command
import human_baseline_log as journal_api


def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def write(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block)
    return h.hexdigest()
def relative(root,name):
    p=(root/name).resolve()
    if not p.is_relative_to(root.resolve()):raise ValueError('Path outside public packet: '+name)
    return p
def verify_files(root,files):
    for name,digest in files.items():
        p=relative(root,name)
        if not p.is_file() or sha(p)!=digest:raise ValueError('Missing/changed public file: '+name)
def case_doc(case):
    folder=PACKET/'cases'/case
    if not folder.is_dir():raise ValueError('Unknown issued case')
    m=read(folder/'manifest.json');verify_files(folder,m['files']);return folder,m
def call(args,log,timeout,**kw):
    log.parent.mkdir(parents=True,exist_ok=True)
    if log.exists():raise ValueError('Do not overwrite command logs')
    started=time.monotonic();receipt={'argv':list(map(str,args)),'started_utc':datetime.now(timezone.utc).isoformat()}
    try:
        with log.open('wb') as f:p=process.run(args,stdout=f,stderr=process.STDOUT,timeout=timeout,**kw)
        receipt['returncode']=p.returncode
        if p.returncode:raise RuntimeError('Command failed; see '+str(log))
    except BaseException as exc:
        receipt['error']=str(exc)
        if args[:2]==['docker','run'] and '--name' in args:
            process.run(['docker','kill',args[args.index('--name')+1]],capture_output=True,timeout=30)
        raise
    finally:
        receipt['elapsed_seconds']=time.monotonic()-started;write(log.with_suffix('.receipt.json'),receipt)
def identity(image):return json.loads(process.check_output(['docker','image','inspect',image],text=True,timeout=30))[0]['Id']
def gate(work):
    config=read(work/'workbench.json');doc,events=journal_api.events(Path(config['journal']))
    if sha(doc['casepack_manifest'])!=doc['casepack_sha256']:raise ValueError('Bound casepack changed')
    bound=read(doc['casepack_manifest'])
    if bound['case']!=config['case'] or bound['automatic_lock_sha256']!=read(PACKET/'packet.json')['automatic_lock_sha256']:
        raise ValueError('Journal case/lock mismatch')
    if not events or events[-1]['activity']=='stopped':raise ValueError('Record first activity; do not continue a stopped attempt')
    elapsed=(datetime.now(timezone.utc)-datetime.fromisoformat(events[0]['timestamp_utc'])).total_seconds()
    limit=read(PACKET/'cases'/config['case']/'manifest.json')['budgets']['max_wall_seconds']
    if elapsed>=limit:raise ValueError('Wall budget expired. Stop journal and submit incomplete attempt; do not hide failure')
    return config,limit-elapsed
def tool(work):
    records=read(work/'context/operator_registry.json')['tools']
    if len(records)!=1:raise ValueError('One complete case workflow required')
    return records[0]


def main(a):
    if a.command=='verify':
        verify_files(PACKET,read(PACKET/'checksums.json'))
        print('All issued public files match checksums. Human analysis not started.');return
    if a.command=='load':
        logs=Path(a.output).resolve();logs.mkdir(parents=True,exist_ok=False)
        index=read(PACKET/'environments/index.json')
        for item in index['images']:
            if not any(r in ('method_base:'+a.case,'sif_builder_image','singularity_helper') for r in item['roles']):continue
            file=PACKET/'environments'/item['folder']/item['archive']['path']
            if sha(file)!=item['archive']['sha256']:raise ValueError('Archive checksum differs')
            with file.open('rb') as f:call(['docker','load'],logs/(item['folder']+'.log'),900,stdin=f)
            if identity(item['image_id'])!=item['image_id']:raise ValueError('Loaded identity differs')
        write(logs/'host.json',dict(platform=platform.platform(),machine=platform.machine(),logical_cpus=os.cpu_count(),
            docker_version=process.check_output(['docker','version','--format','{{json .}}'],text=True,timeout=30),
            timing_scope='Coordinator environment preparation, not human adapter work'))
        return
    work=Path(a.work).resolve()
    if a.command=='prepare':
        folder,m=case_doc(a.case);work.mkdir(parents=True,exist_ok=False)
        write(work/'workbench.json',{'case':a.case,'journal':str(Path(a.journal).resolve()),'builds':[]})
        gate(work)
        ctx=work/'context';ctx.mkdir();shutil.copytree(PACKET/'common/runtime',ctx/'runtime')
        shutil.copytree(folder/'sources',ctx/'sources');(ctx/'helpers').mkdir()
        text=(PACKET/'common/Dockerfile.example').read_text()
        text=text.replace('COPY helpers/ /opt/biopack/helpers/','COPY helpers/ /opt/biopack/helpers/\nCOPY sources/ /opt/biopack/sources/')
        (ctx/'Dockerfile').write_text(text)
        (ctx/'operator_adapter.py').write_text('def run(request, loaded, output):\n    raise NotImplementedError("Implement the original method independently using the public API")\n')
        write(ctx/'operator_registry.json',{'tools':[dict(tool_id='human_'+a.case,contract_id=m['contract_id'],adapter='operator_adapter:run',
            adapter_version='operator-1',package='biopack',version='FILL_ORIGINAL_VERSION',original_entrypoint='FILL_ORIGINAL_ENTRYPOINT',
            source={'public_sources':'sources.json in issued case'},assets=[],adapter_auxiliary_files=[])]})
        shutil.copyfile(folder/'adapter-api.txt',work/'adapter-api.txt')
        write(work/'goal.json',{'goal':m['goal'],'interface':m['contract_id'],'budgets':m['budgets']})
        print('Infrastructure prepared. Operator must implement original-method call; no scientific code supplied.');return
    if a.command in ('build','run','export'):config,remaining=gate(work)
    else:config=read(work/'workbench.json')
    folder=PACKET/'cases'/config['case'];m=read(folder/'manifest.json')
    if a.command=='build':
        number=len(config['builds'])
        if number>m['budgets']['max_repairs']:raise ValueError('Initial build plus three repairs exhausted')
        runtime_files={name:item['sha256'] for name,item in read(PACKET/'common/manifest.json')['common_source_files'].items()}
        verify_files(work/'context/runtime',runtime_files)
        verify_files(work/'context',{name:h for name,h in m['files'].items() if name.startswith('sources/')})
        if tool(work)['contract_id']!=m['contract_id']:raise ValueError('Do not change the issued interface')
        for p in (work/'context').rglob('*'):
            if p.is_symlink():raise ValueError('Build context must not contain symlinks to host files')
            if p.name in ('connection.json','.env') or p.suffix.lower() in ('.pem','.key'):raise ValueError('Remove credentials from build context')
        if tool(work)['version']=='FILL_ORIGINAL_VERSION':raise ValueError('Complete version and entrypoint metadata first')
        dest=work/'builds'/str(number);dest.mkdir(parents=True)
        # Preserve every submitted build snapshot, even when it fails.
        shutil.copytree(work/'context',dest/'context')
        config['builds'].append(str(dest));write(work/'workbench.json',config)
        tag='biopack-human-base:'+config['case'];base=m['base_image_id']
        process.run(['docker','tag',base,tag],check=True,timeout=30)
        if identity(tag)!=base:raise ValueError('Base identity differs')
        call(['docker','build','--pull=false','--network','default','--build-arg','BASE_IMAGE='+tag,'--iidfile',str(dest/'image-id.txt'),str(dest/'context')],
            dest/'build.log',min(remaining,m['budgets']['build_timeout_seconds']))
        image=(dest/'image-id.txt').read_text().strip()
        if identity(image)!=image:raise ValueError('Built image identity differs')
        write(work/'current-image.json',{'image_id':image,'build':number,'registry_sha256':sha(work/'context/operator_registry.json')})
        print('Built '+image);return
    if a.command in ('run','export'):
        current=read(work/'current-image.json');image=current['image_id'];record=tool(work)
        if current['registry_sha256']!=sha(work/'context/operator_registry.json'):raise ValueError('Registry changed after build; rebuild first')
    if a.command=='run':
        descriptor=m['requests'][a.input-1];rp=folder/descriptor['path']
        if sha(rp)!=descriptor['sha256']:raise ValueError('Public request changed')
        req=read(rp);stage=work/'runs'/str(uuid.uuid4());stage.mkdir(parents=True)
        for name in ('inputs','assets','run','work','cache','output'):(stage/name).mkdir()
        staged=json.loads(json.dumps(req))
        for role,d in staged['inputs'].items():
            original=relative(rp.parent,d['path'])
            if sha(original)!=d['sha256']:raise ValueError('Public input changed')
            name=role+original.suffix;shutil.copyfile(original,stage/'inputs'/name);d['path']='/inputs/'+name
            if d.get('index'):
                index=relative(rp.parent,d['index']);shutil.copyfile(index,stage/'inputs'/(role+'.index'));d['index']='/inputs/'+role+'.index'
        write(stage/'run/request.json',staged);shutil.copyfile(rp,stage/'run/original-request.json')
        for name in ('work','cache','output'):(stage/name).chmod(0o777)
        if a.runtime=='docker':
            cmd=runtime_command('docker',image,stage,stage/'output',stage/'work',stage/'cache',req,record['tool_id'],image,sha(rp))
        else:
            sif=work/'delivery/image.sif'
            if not sif.is_file():raise ValueError('Run export to create native SIF first')
            exported=read(work/'delivery/image.json')
            if exported['image_id']!=image or sha(sif)!=exported['sif_sha256']:raise ValueError('Stale/changed SIF; export the current build')
            helper=read(PACKET/'packet.json')['singularity_helper']
            cmd=helper_command('singularity',helper,str(sif),stage,stage/'output',req,record['tool_id'],sha(sif),sha(rp))
        write(stage/'input-receipt.json',{'request_sha256':sha(rp),'image_id':image,'runtime':a.runtime,'input_number':a.input})
        print('Run output: '+str(stage/'output'),flush=True)
        call(cmd,stage/'runtime.log',min(remaining,req['execution']['timeout_seconds']))
        result=read(stage/'output/result.json')
        if result['status']!='passed':raise RuntimeError('Public interface/execution failed; inspect result and logs')
        print('Public checks passed. Independent original-method comparison is pending.');return
    if a.command=='export':
        dest=work/'delivery';dest.mkdir(exist_ok=False);dest.chmod(0o777)
        with (dest/'image.docker.tar').open('wb') as stream,(dest/'docker-save.log').open('wb') as errors:
            process.run(['docker','save',image],stdout=stream,stderr=errors,check=True,timeout=min(remaining,900))
        builder=read(PACKET/'packet.json')['sif_builder_image']
        call(['docker','run','--rm','--name','human-sif-'+uuid.uuid4().hex,'--network','none','--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges',
            '--mount',f'type=bind,source={dest},target=/artifacts','--tmpfs','/tmp:rw,exec,size=4096m',
            '-e','APPTAINER_TMPDIR=/tmp','-e','APPTAINER_CACHEDIR=/tmp/cache','-e','HOME=/tmp',builder,
            'build','--disable-cache','/artifacts/image.sif','docker-archive:///artifacts/image.docker.tar'],dest/'sif-build.log',min(gate(work)[1],900))
        if not (dest/'image.sif').is_file():raise RuntimeError('No SIF produced')
        write(dest/'image.json',dict(image_id=image,sif_sha256=sha(dest/'image.sif'),docker_archive_sha256=sha(dest/'image.docker.tar')))
        return
    if a.command=='submit':
        summary=journal_api.report(Path(config['journal']))
        if summary['status']!='stopped':raise ValueError('Stop journal before submission')
        dest=work/'submission';dest.mkdir(exist_ok=False)
        write(dest/'activity-summary.json',summary)
        for name in ('operator.json','events.jsonl'):shutil.copyfile(Path(config['journal'])/name,dest/name)
        bound=read(Path(config['journal'])/'operator.json')['casepack_manifest']
        shutil.copyfile(bound,dest/'bound-case.json')
        complete=all((work/name).is_file() for name in ('delivery/image.sif','delivery/image.docker.tar','delivery/image.json','current-image.json'))
        if complete:
            exported=read(work/'delivery/image.json');current=read(work/'current-image.json')
            complete=exported['image_id']==current['image_id'] and exported['sif_sha256']==sha(work/'delivery/image.sif') and exported['docker_archive_sha256']==sha(work/'delivery/image.docker.tar')
        receipt=dict(case=config['case'],status='ready_for_external_judge' if complete else 'incomplete',human_activity=summary,
            scientific_acceptance='not_run',note='No hidden evaluator or reference supplied. All failed builds/runs are in the work directory.')
        if complete:
            current=read(work/'current-image.json');receipt['image_id']=current['image_id']
            registry=read(Path(config['builds'][current['build']])/'context/operator_registry.json')['tools'][0]
            write(dest/'tool.json',registry)
            with tarfile.open(dest/'source.tar.gz','w:gz') as tar:
                tar.add(Path(config['builds'][current['build']])/'context',arcname='context',recursive=True)
            for key,p in [('tool_record',dest/'tool.json'),('source_archive',dest/'source.tar.gz'),('docker_archive',work/'delivery/image.docker.tar'),('sif',work/'delivery/image.sif')]:
                receipt[key]={'path':os.path.relpath(p,dest),'sha256':sha(p)}
        write(dest/'submission.json',receipt);print(str(dest/'submission.json'))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('verify')
    q=sub.add_parser('load');q.add_argument('--case',required=True);q.add_argument('--output',required=True)
    q=sub.add_parser('prepare');q.add_argument('--case',required=True);q.add_argument('--work',required=True);q.add_argument('--journal',required=True)
    for command in ('build','export','submit'):
        q=sub.add_parser(command);q.add_argument('--work',required=True)
    q=sub.add_parser('run');q.add_argument('--work',required=True);q.add_argument('--input',type=int,choices=(1,2),required=True);q.add_argument('--runtime',choices=('docker','singularity'),required=True)
    main(p.parse_args())

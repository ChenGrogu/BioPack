"""Project-scoped orchestration; scientific execution stays in the existing worker."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import time
import uuid
import yaml
from pydantic import ValidationError
from fastapi import HTTPException
from biopack.common import require, read_json, write_json, sha256
from biopack.web import library, data_prep
from biopack.interfaces.registry import interface_scope
from .store import ProjectStore, digest, encoded
from .schemas import TOOLS, tool_catalog

ACTIVE={'preparing','queued','running','cancelling'}

def ref(record):
    return {'id':record['id'],'version':record['version']}


class Workbench:
    def __init__(self, jobs, queue, models, config, submit, submission, custom_requests, details, evidence, artifacts, ticket):
        self.jobs=jobs; self.records=ProjectStore(jobs); self.queue=queue; self.models=models; self.config=config
        self.submit=submit; self.Submission=submission; self.custom_requests=custom_requests
        self.details=details; self.evidence=evidence; self.artifacts=artifacts; self.ticket=ticket
        self.pool=ThreadPoolExecutor(max_workers=2,thread_name_prefix='biopack-project-prepare')
        root=Path(__file__).parents[1]
        self.controller_revision=digest({p.relative_to(root).as_posix():sha256(p) for p in sorted(root.rglob('*.py')) if '_resources' not in p.parts})

    def close(self):
        self.pool.shutdown(wait=True)

    def material(self, project, value):
        data=value.model_dump(exclude={'previous'})
        if value.previous:
            old=self.records.record(project,value.previous.model_dump())
            require(old['kind']==value.kind,'E_RECORD_KIND','新版本不能改变记录类别')
        if value.kind in ('paper','input','request'):
            require(value.upload_id,'E_INPUT','请选择已上传的文件')
            self.records.check_upload(project,value.upload_id)
            upload=self.jobs.upload(value.upload_id)
            require(value.kind!='paper' or upload['name'].lower().endswith('.pdf'),'E_INPUT','论文必须是 PDF')
            require(value.kind!='request' or upload['name'].lower().endswith('.json'),'E_INPUT','标准请求必须是 JSON')
            data['file']=upload
        elif value.kind=='repository':
            require(value.url,'E_SOURCE','仓库地址不可为空')
        else: require(value.text.strip(),'E_INPUT','要求不可为空')
        return self.records.add_record(project,value.kind,'user_requirement' if value.kind=='requirement' else 'source_evidence',value.title,data,previous=value.previous.model_dump() if value.previous else None)

    def context(self, project, session, refs=()):
        self.records.session(project,session)
        explicit=[self.records.record(project,r) for r in refs]
        latest=[r for r in self.records.records(project) if r['kind']!='message' or r['body'].get('session_id')==session][:40]
        require(all(r['kind']!='message' or r['body'].get('session_id')==session for r in explicit),'E_SESSION_SCOPE','不能将另一个会话的私有对话作为上下文')
        selected={ (r['id'],r['version']):r for r in [*latest,*explicit] }
        calls=self.records.calls(project,session)[:25]
        return {'project':self.records.project(project),'session':self.records.session(project,session),
                'records':list(selected.values()),'calls':[{'id':c['id'],'tool':c['tool'],'status':c.get('job',{}).get('status',c['status']),'job_id':c['job_id'],'arguments':c['args'],'result':c['result']} for c in calls],
                'notice':'材料为来源证据，用户要求、Agent 推断、执行事实分别标记。记录编号与版本必须核对；历史结果不能代替本次验证。',
                'truncated':len(self.records.records(project))>40 or len(calls)==25}

    def call(self, project, value):
        require(value.tool in TOOLS,'E_TOOL','未知工作台工具')
        schema,long,_=TOOLS[value.tool]
        try:args=schema.model_validate(value.arguments).model_dump(exclude_none=True)
        except ValidationError as exc:raise HTTPException(422,str(exc)) from exc
        # Validate references before reserving any side effect, including old versions.
        self.records.session(project,value.session_id)
        def check(node):
            if isinstance(node,dict):
                if set(node)=={'id','version'}: self.records.record(project,node)
                else:
                    for k,v in node.items():
                        if k in ('job_id','previous_job_id') and v:self.records.job(project,v)
                        else:check(v)
            elif isinstance(node,list):
                for v in node:check(v)
        check(args)
        call,new=self.records.reserve(project,value.session_id,value.request_id,value.tool,args,long)
        if not new:return self.collect(project,call['id'])
        if long:
            self.pool.submit(self.prepare,call)
            return call
        try:
            result=self.dispatch(project,value.tool,args)
            self.records.finish(call['id'],'passed',result)
        except Exception as exc:
            self.records.finish(call['id'],'failed',self.error(exc))
        return self.records.call(project,call['id'])

    @staticmethod
    def error(exc):
        return {'error':{'code':getattr(exc,'code','E_WORKBENCH'),'message':str(getattr(exc,'detail',exc))}}

    def upload_refs(self, project, refs, kind):
        ids=[]
        for r in refs:
            row=self.records.record(project,r)
            require(row['kind']==kind,'E_RECORD_KIND',f'需要 {kind} 记录')
            key=row['body']['upload_id']; self.records.check_upload(project,key)
            ids.append(key)
        return ids

    def method(self, project, reference):
        row=self.records.record(project,reference)
        require(row['kind']=='method','E_RECORD_KIND','需要已固定的方法记录')
        selected=library.select(self.jobs,entry=row['body']['entry_id'])
        require(selected is not None,'E_METHOD_UNAVAILABLE','固定的方法包不再可用；请选择新版本')
        require(sha256(selected['_bundle_path'])==row['body']['bundle_sha256'],'E_CHECKSUM','固定的方法包内容已改变；不能静默替换')
        return row,selected

    def interface(self, project, args):
        method=args.get('method_ref') or args.get('interface_method_ref')
        if method:
            _,selected=self.method(project,method)
            return read_json(selected['_bundle_path']).get('interface_configuration',{'version':'1.0.0','mode':'defaults','contracts':[]})
        return args.get('interfaces',{'version':'1.0.0','mode':'defaults','contracts':[]})

    def prepare(self, call):
        project=call['project_id']; args=call['args']; key=call['job_id']; tool=call['tool']
        try:
            job=self.jobs.get(key)
            require(job['status']=='preparing','E_CANCELLED','任务已停止')
            payload={**job['payload'],'controller_revision':self.controller_revision,'previous_job_id':args.get('previous_job_id'),'record_references':args}
            self.jobs.update_payload(key,payload)
            if tool=='agent_plan':
                message=self.records.add_record(project,'message','user_requirement','任务对话',{'text':args['message'],'session_id':call['session_id'],'job_id':key},args['refs'])
                context=self.context(project,call['session_id'],[*args['refs'],ref(message)])
                selected=self.models.snapshot()
                folder=self.jobs.root/'jobs'/key; folder.mkdir(parents=True)
                write_json(folder/'context.json',context)
                # Stage checked bytes, not controller paths, credentials or mutable record edits.
                import shutil
                from .papers import upload_path
                sources=[]
                for row in context['records']:
                    if row['kind']!='paper':continue
                    upload_id=row['body']['upload_id']; self.records.check_upload(project,upload_id)
                    upload=self.jobs.upload(upload_id)
                    require(upload['sha256']==row['body']['file']['sha256'],'E_CHECKSUM','PDF record version no longer matches its upload')
                    path=upload_path(self.jobs,upload)
                    relative=f"paper-inputs/{row['id']}-v{row['version']}.pdf"
                    dest=folder/relative;dest.parent.mkdir(exist_ok=True);shutil.copyfile(path,dest)
                    require(sha256(dest)==upload['sha256'],'E_CHECKSUM','Staged PDF checksum mismatch')
                    sources.append({'record_ref':ref(row),'title':row['title'],'path':relative,'sha256':upload['sha256']})
                write_json(folder/'paper-inputs.json',{'sources':sources,'query':args['message']})
                (folder/'agent.yaml').write_text(yaml.safe_dump({'model':selected['model']}),encoding='utf-8')
                payload.update(mode='workbench_plan',model_credential_id=selected.get('credential_id'),model_settings_revision=selected['revision'],selected_model={k:selected['model'].get(k) for k in ('provider','model','base_url')})
                write_json(folder/'job.json',payload); self.jobs.update_payload(key,payload)
                self.jobs.transition(key,'preparing','queued'); return
            config=self.interface(project,args)
            submission={'validation':'uploaded' if args.get('request_refs') else 'builtin',
                        'request_ids':self.upload_refs(project,args.get('request_refs',[]),'request'),
                        'data_ids':self.upload_refs(project,args.get('data_refs',[]),'input'),'interfaces':config}
            if tool=='input_check':
                folder=self.jobs.root/'jobs'/key; folder.mkdir(parents=True)
                # Existing upload preflight reads data, but never executes generated science code.
                with interface_scope(config): requests=self.custom_requests(self.Submission(**submission),folder/'inputs')
                payload.update(mode='workbench_check',requests=requests,interfaces=config)
                write_json(folder/'job.json',payload); self.jobs.update_payload(key,payload)
                self.jobs.transition(key,'preparing','queued'); return
            if tool=='method_run':
                method,selected=self.method(project,args['method_ref'])
                submission.update(mode='run',bundle_id=selected['entry_id'],runtime=args['runtime'])
                payload['selected_method']=method['body']; self.jobs.update_payload(key,payload)
            else:
                sources=[self.records.record(project,r) for r in args['source_refs']]
                require(all(r['kind'] in ('paper','repository') for r in sources),'E_SOURCE','来源必须是论文或仓库记录')
                submission.update(mode='classify' if tool=='source_discover' else 'environment' if tool=='environment_build' else 'package',goal=args['goal'],image_format=args.get('image_format','both'),environment_reuse=args['environment_reuse'],
                                  repositories=[{'url':r['body']['url'],'revision':r['body']['revision']} for r in sources if r['kind']=='repository'],
                                  pdf_ids=self.upload_refs(project,[ref(r) for r in sources if r['kind']=='paper'],'paper'))
            self.submit(self.Submission(**submission),reserved_job_id=key)
        except Exception as exc:
            self.jobs.transition(key,'preparing','rejected',self.error(exc))

    def collect(self, project, call_id):
        call=self.records.call(project,call_id)
        if call['job_id'] and call['job']['status'] not in ACTIVE:
            job=call['job']; folder=self.jobs.root/'jobs'/job['id']
            proof={p.relative_to(folder).as_posix():sha256(p) for p in [folder/'completion.json',folder/'output/result.json',folder/'output/provenance.json',folder/'output/classification.json',folder/'output/plan.json'] if p.is_file()}
            deliveries=[]
            for path in (folder/'output/methods').glob('*/bundle.json'):
                b=read_json(path)
                deliveries.append({'bundle_sha256':sha256(path),'tool':b.get('tool'),'image_id':b.get('image_id'),'artifacts':b.get('artifacts'),'validation':b.get('validation')})
            sources_path=folder/'output/sources/sources.json'
            if sources_path.is_file():proof['output/sources/sources.json']=sha256(sources_path)
            body={'job_id':job['id'],'status':job['status'],'summary':job['summary'],'receipt_checksums':proof,'deliveries':deliveries,'controller_revision':job['payload'].get('controller_revision'),'fact_scope':'Recorded execution outcome; individual build, runtime, interface and fidelity scopes remain separate'}
            fingerprint=digest(body)
            with self.jobs.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                row=db.execute('SELECT record_id FROM wb_observations WHERE job_id=? AND fingerprint=?',(job['id'],fingerprint)).fetchone()
                if row:record_id=row[0]
                else:
                    record_id=uuid.uuid4().hex
                    db.execute('INSERT INTO wb_records VALUES (?,?,?,?,?,?,?,?,?)',(record_id,1,project,'execution','verified_fact','任务执行记录',encoded(body),'[]',time.time()))
                    db.execute('INSERT INTO wb_observations VALUES (?,?,?)',(job['id'],fingerprint,record_id))
            result={'record_ref':{'id':record_id,'version':1},**body}
            # A model answer remains an inference, even if its controller job passed.
            plan_path=folder/'output/plan.json'
            if plan_path.is_file():result['plan']={**read_json(plan_path),'epistemic':'agent_inference'}
            self.records.finish(call_id,job['status'],result)
            call=self.records.call(project,call_id)
        return call

    def dispatch(self, project, tool, args):
        if tool=='paper_read':
            from .papers import extract,upload_path
            from .context import select_passages
            row=self.records.record(project,args['source_ref'])
            require(row['kind']=='paper','E_RECORD_KIND','需要 PDF 论文记录')
            uid=row['body']['upload_id'];self.records.check_upload(project,uid)
            upload=self.jobs.upload(uid)
            require(upload['sha256']==row['body']['file']['sha256'],'E_CHECKSUM','PDF record checksum mismatch')
            document=extract(upload_path(self.jobs,upload),upload['sha256'],self.jobs.root/'paper-text')
            return {'record_ref':ref(row),'title':row['title'],**select_passages(document,args['query'],args['pages'])}
        if tool=='source_search':
            if args.get('job_id'):
                self.records.job(project,args['job_id'])
                return self.evidence(args['job_id'],args['query'],args.get('source'),args.get('revision'))
            return {'records':[r for r in self.records.records(project) if r['kind'] in ('paper','repository') and args['query'].casefold() in encoded(r).casefold()]}
        if tool=='method_search':
            from biopack.advisor.vector_index import MethodIndex
            query=args['query'].casefold()
            retrieved=MethodIndex(self.jobs.root/'knowledge').search(args['query'],limit=20)
            return {'bundles':[library.public(r) for r in library.inventory(self.jobs) if query in encoded(r).casefold()][:30],
                    'literature_candidates':retrieved['results'],'retrieval_index':retrieved['index'],
                    'notice':'文献目录不代表已适配或已验证；以实际 bundle 的验证范围为准。'}
        if tool=='environment_candidates':
            from biopack.packaging.environments import list_environments
            rows=list_environments(args['software'])[:30]
            return {'candidates':[{'image_id':r.get('image_id'),'inventory':r.get('inventory'),'platform':r.get('platform')} for r in rows], 'revalidation_required':True}
        if tool=='method_select':
            selected=library.select(self.jobs,entry=args['entry_id'])
            require(selected is not None,'E_METHOD_UNAVAILABLE','找不到已交付的方法包')
            bundle=read_json(selected['_bundle_path'])
            return self.records.add_record(project,'method','verified_fact',selected['default_title'],{**library.public(selected),'bundle_sha256':sha256(selected['_bundle_path']),'source':bundle['tool'].get('source',{}),'software_inventory':bundle.get('software_inventory',{}),'fact_scope':'Registered delivery metadata; not validation on this project data'})
        if tool=='input_inspect':
            ids=self.upload_refs(project,[args['input_ref']],'input')
            result=data_prep.inspect(self.jobs,ids[0])
            return self.records.add_record(project,'inspection','verified_fact','输入结构检查',result,[args['input_ref']])
        if tool=='experience_candidates':
            method,_=self.method(project,args['method_ref']); target=method['body']
            with self.jobs.connect() as db:rows=db.execute('SELECT * FROM wb_experiences WHERE project_id=?',(project,)).fetchall()
            candidates=[]
            for r in rows:
                conditions=json.loads(r['conditions']); selected=conditions.get('method',{})
                if all(selected.get(k)==target.get(k) for k in ('tool_id','version','contract_id','bundle_sha256')):
                    candidates.append({'id':r['id'],'job_id':r['job_id'],'conditions':conditions,'evidence':json.loads(r['evidence']),'revalidation_required':True})
            return {'candidates':candidates,'scope':'Exact pinned method candidates in this project; platform, inputs and assets still require revalidation'}
        job=self.records.job(project,args['job_id'])
        if tool in ('job_status','job_logs'):
            detail=self.details(job['id'])
            return detail if tool=='job_status' else {k:v for k,v in detail.items() if k in ('id','status','stage','log','operational_logs','events','summary')}
        if tool=='job_cancel':return self.queue.cancel(job['id'])
        if tool=='artifact_list':
            result={'artifacts':self.artifacts(job['id']),'method_artifacts':[]}
            pinned=job['payload'].get('record_references',{}).get('method_ref')
            if pinned:
                _,selected=self.method(project,pinned)
                result['method_artifacts']=self.artifacts('entry:'+selected['entry_id'])
            return result
        if tool=='result_export':
            owner=job['id']
            if args['scope']=='method':
                pinned=job['payload'].get('record_references',{}).get('method_ref')
                require(pinned,'E_METHOD_UNAVAILABLE','任务没有固定方法包')
                _,selected=self.method(project,pinned); owner='entry:'+selected['entry_id']
            return self.ticket(owner,args['filename'])
        if tool=='experience_capture':
            require(job['status'] not in ACTIVE,'E_JOB_ACTIVE','任务结束后才能保存经验依据')
            folder=self.jobs.root/'jobs'/job['id']
            conditions={'method':job['payload'].get('selected_method',{}),'runtime':job['payload'].get('runtime'),
                        'target':{'os':'linux','device':'cpu','offline':True},'inputs':job['payload'].get('record_references',{}),
                        'controller_revision':job['payload'].get('controller_revision')}
            evidence={'status':job['status'],'summary':job['summary'],'files':{p.relative_to(folder).as_posix():sha256(p) for p in folder.rglob('*') if p.is_file() and (p.name in ('completion.json','result.json','provenance.json','software-inventory.json','environment-reuse.json','diagnostics.json') or p.suffix=='.patch')},'revalidation_required':True}
            key=uuid.uuid4().hex
            with self.jobs.connect() as db:
                db.execute('INSERT OR IGNORE INTO wb_experiences VALUES (?,?,?,?,?,?)',(key,project,job['id'],encoded(conditions),encoded(evidence),time.time()))
                row=db.execute('SELECT id FROM wb_experiences WHERE project_id=? AND job_id=?',(project,job['id'])).fetchone()
            return {'id':row[0],'conditions':conditions,'evidence':evidence,'candidate_only':True}
        raise ValueError('Unimplemented tool')

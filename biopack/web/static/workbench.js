'use strict';
const $=id=>document.getElementById(id), active=new Set(['preparing','queued','running','cancelling']);
const state={project:null,session:null,records:[],calls:[],method:null,job:null,selected:new Set(),busy:false,lastFiles:null,retryPlan:null};
const labels=BioPackI18n.dictionary({paper:"论文",repository:"仓库",input:"输入",request:"标准请求",requirement:"要求",method:"方法",execution:"执行记录",inspection:"数据检查",message:"对话"});
const epistemic=BioPackI18n.dictionary({source_evidence:"来源证据",user_requirement:"用户要求",agent_inference:"Agent 推断",verified_fact:"执行事实"});
function node(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e}
function notice(message){$('notice').textContent=message;$('notice').hidden=!message}
function reference(r){return {id:r.id,version:r.version}}
function projectPath(suffix=''){if(!state.project)throw Error(BioPackI18n.t("请先创建或选择项目"));return '/api/projects/'+state.project+suffix}
async function api(path,body,method){const options={method:method||(body?'POST':'GET'),credentials:'same-origin'};if(body instanceof FormData)options.body=body;else if(body){options.headers={'Content-Type':'application/json'};options.body=JSON.stringify(body)}const r=await fetch(path,options);if(r.status===401){$('login').hidden=false;$('workspace').hidden=true;throw Error(BioPackI18n.t("请连接本地后台"))}const data=await r.json();if(!r.ok){const error=Error(typeof data.detail==='string'?data.detail:JSON.stringify(data));error.status=r.status;throw error}return data}
function guarded(fn){return async e=>{if(e)e.preventDefault();if(state.busy)return;state.busy=true;const submit=e?.currentTarget?.tagName==='FORM'?e.currentTarget.querySelector('button:not([type=button])'):e?.currentTarget;if(submit?.tagName==='BUTTON')submit.disabled=true;notice('');try{await fn(e)}catch(err){notice(err.message)}finally{state.busy=false;if(submit?.tagName==='BUTTON')submit.disabled=false}}}
async function invoke(tool,args){
 if(!state.session)throw Error(BioPackI18n.t("请先创建会话"));
 const key='biopack.pending.'+state.project+'.'+state.session,content=JSON.stringify({tool,arguments:args});
 let pending=JSON.parse(localStorage.getItem(key)||'null');
 if(pending&&pending.content!==content)throw Error(BioPackI18n.t("存在响应未确认的提交。请使用“核对 / 重试待确认提交”，先查明原任务状态。"));
 if(!pending){pending={content,request_id:crypto.randomUUID()};localStorage.setItem(key,JSON.stringify(pending))}
 let result;
 try{result=await api(projectPath('/calls'),{session_id:state.session,request_id:pending.request_id,tool,arguments:args})}
 catch(e){if(e.status>=400&&e.status<500)localStorage.removeItem(key);$('retry-pending').hidden=!localStorage.getItem(key);throw e}
 localStorage.removeItem(key);$('retry-pending').hidden=true;
 if(result.status==='failed')throw Error(result.result?.error?.message||BioPackI18n.t("工具执行失败"));
 if(result.job_id)state.job=result.job_id;await refresh();return result;
}
async function refresh(){if(!state.project||!state.session)return;const project=state.project,session=state.session;const [records,calls]=await Promise.all([api(projectPath('/records')),api(projectPath('/calls?session='+session))]);if(state.project!==project||state.session!==session)return;state.records=records;state.calls=calls;const pendingKey='biopack.pending.'+project+'.'+session;const pending=JSON.parse(localStorage.getItem(pendingKey)||'null');if(pending&&calls.some(c=>c.request_id===pending.request_id))localStorage.removeItem(pendingKey);const methods=records.filter(r=>r.kind==='method');if(!state.method||!methods.some(r=>r.id===state.method.id))state.method=methods[0]||null;renderRecords();renderConversation();renderJobs();renderMethod();if(state.job)await showJob(state.job)}
function renderRecords(){const target=$('records');target.replaceChildren();for(const r of state.records.filter(r=>!['message','execution','inspection'].includes(r.kind))){const row=node('div',undefined,'record');const label=node('label');if(['paper','repository','input','request'].includes(r.kind)){const box=node('input');box.type='checkbox';box.checked=state.selected.has(r.id);box.onchange=()=>box.checked?state.selected.add(r.id):state.selected.delete(r.id);label.append(box)}label.append(node('span',r.title));row.append(label);const meta=node('div',undefined,'meta');meta.append(node('span',labels[r.kind]||r.kind,'tag'),node('span',epistemic[r.epistemic]||r.epistemic),node('div',r.id.slice(0,10)+' · v'+r.version));row.append(meta);const view=node('button',BioPackI18n.t("查看记录"),'quiet');view.onclick=()=>{$('record-json').textContent=JSON.stringify(r,null,2);$('record-dialog').showModal()};row.append(view);if(r.kind==='method'){const use=node('button',BioPackI18n.t("设为当前方法"),'quiet');use.onclick=()=>{state.method=r;renderMethod()};row.append(use)}target.append(row)}}
function renderConversation(){
 const target=$('conversation');target.replaceChildren();
 const messages=state.records.filter(r=>r.kind==='message'&&r.body.session_id===state.session);
 const events=[...messages.map(r=>({time:r.created,message:r})),...state.calls.filter(c=>c.tool==='agent_plan').map(c=>{
  const message=messages.find(r=>r.body.job_id===c.job_id)||messages.filter(r=>r.body.text===c.args.message&&r.created>=c.created).sort((a,b)=>a.created-b.created)[0];
  return {time:(message?.created||c.created)+0.0001,call:c};
 })].sort((a,b)=>a.time-b.time);
 for(const event of events){
  if(event.message){const el=node('div',undefined,'message');el.append(node('span',BioPackI18n.t('用户要求'),'tag'),node('div',event.message.body.text));target.append(el);continue}
  const c=event.call,el=node('div',undefined,'message agent');el.dataset.callId=c.id;
  el.append(node('span',BioPackI18n.t('Agent 推断'),'tag inference'));
  const plan=c.result?.plan,status=c.job?.status||c.status;
  if(plan){el.append(node('div',plan.answer));for(const s of plan.suggestions||[]){const button=node('button',BioPackI18n.t('执行建议：')+s.tool+' · '+s.reason,'secondary');button.onclick=guarded(async()=>{button.disabled=true;try{await invoke(s.tool,JSON.parse(s.arguments_json))}finally{button.disabled=false}});el.append(button)}}
  else{
   el.append(node('div',BioPackI18n.t('规划任务 ')+status+' · '+c.job_id));
   const error=c.result?.error||c.result?.summary?.error||c.job?.summary?.error;
   if(error)el.append(node('p',(error.code||'E_MODEL')+' · '+error.message,'plan-error'));
   if(['failed','rejected','interrupted','cancelled'].includes(status)){
    const retry=node('button',BioPackI18n.t('编辑后重新提问'),'secondary');retry.dataset.retryPlan=c.id;
    retry.onclick=()=>{state.retryPlan={job_id:c.job_id,refs:c.args.refs||[]};$('message').value=c.args.message||'';state.selected=new Set(state.retryPlan.refs.map(r=>r.id));renderRecords();$('message').focus();notice(BioPackI18n.t('已恢复问题和材料。点击获取建议会创建新尝试，原失败记录保留。'))};el.append(retry);
   }
  }
  target.append(el);
 }
 if(!target.children.length)target.append(node('p',BioPackI18n.t('导入论文、仓库和输入后，可以对话规划下一步，也可以直接选择方法执行。'),'empty'));
}
function renderMethod(){const r=state.method;let versions='';if(r){const inventory=r.body.software_inventory||{},identity=(r.title+' '+r.body.tool_id).toLowerCase().replace(/[_-]/g,'');versions=Object.entries({...inventory.python_packages,...inventory.r_packages}).filter(([name])=>name.length>2&&identity.includes(name.toLowerCase().replace(/[_-]/g,''))).map(([name,version])=>name+' '+version).join(' · ')}$('selected-method').textContent=r?`${r.body.organization?.title||r.title}${BioPackI18n.t("\n软件：")}${versions||r.body.version}\n${r.body.contract_id}${BioPackI18n.t("\n镜像 ")}${String(r.body.image_id||'').slice(0,22)}…${BioPackI18n.t("\n固定记录 ")}${r.id.slice(0,10)} / v${r.version}`:BioPackI18n.t("尚未选定方法");$('selected-method').style.whiteSpace='pre-wrap';$('selected-method').title=r?String(r.body.image_id||''):''}
function renderJobs(){const target=$('jobs');target.replaceChildren();for(const c of state.calls.filter(c=>c.job_id)){const b=node('button',undefined,'job'+(state.job===c.job_id?' active':''));const status=c.job?.status||c.status;b.append(node('span',status,'status '+status),node('strong',c.tool),node('div',c.job_id,'job-id'));b.onclick=guarded(async()=>{state.job=c.job_id;renderJobs();await showJob(c.job_id)});target.append(b)}if(!target.children.length)target.append(node('p',BioPackI18n.t("尚无执行任务"),'empty'))}
async function saveExperience(project,id){
 const {result}=await invoke('experience_capture',{job_id:id});
 const pinned=!!result.conditions?.method?.bundle_sha256;
 const message=pinned?'已保存该版本的经验依据。换用新输入时仍需重新验证。':'已保存任务依据。此任务未执行固定版本的分析，不计入该版本的历史经验。';
 state.savedExperience={project,id,message,key:result.id};
 if(state.project===project&&state.job===id)await showJob(id);
}
function renderSavedExperience(target,project,id){
 const saved=state.savedExperience;
 if(saved?.project!==project||saved.id!==id)return;
 const confirmation=node('p',BioPackI18n.t(saved.message)+' · '+saved.key.slice(0,10),'meta');
 confirmation.id='experience-saved';confirmation.setAttribute('role','status');target.append(confirmation);
}
async function showJob(id){const project=state.project;const j=await api(projectPath('/jobs/'+id));if(project!==state.project||id!==state.job)return;if(state.lastFiles&&state.lastFiles.job!==id){state.lastFiles=null;$('downloads').replaceChildren()}const target=$('job-detail');target.replaceChildren(node('h2',BioPackI18n.t("任务详情")),node('p',id,'job-id'),node('p',BioPackI18n.t("状态 ")+j.status+BioPackI18n.t(" · 步骤 ")+(j.stage||j.status),'meta'));const elapsed=j.summary?.console_elapsed_seconds;if(elapsed!==undefined)target.append(node('p',BioPackI18n.t("执行耗时 ")+elapsed.toFixed(2)+BioPackI18n.t(" 秒"),'meta'));const controls=node('div',undefined,'actions wrap');if(active.has(j.status)){const cancel=node('button',BioPackI18n.t("取消任务"),'secondary');cancel.onclick=guarded(()=>invoke('job_cancel',{job_id:id}));controls.append(cancel)}else {const files=node('button',BioPackI18n.t("查看并导出结果"),'secondary');files.onclick=guarded(async()=>{const r=await invoke('artifact_list',{job_id:id});renderFiles(id,r.result)});const experience=node('button',BioPackI18n.t("保存经验依据"),'quiet');experience.onclick=guarded(()=>saveExperience(project,id));controls.append(files,experience)}target.append(controls);renderSavedExperience(target,project,id);
for(const [title,value] of [[BioPackI18n.t("验证与完成记录"),j.summary],[BioPackI18n.t("最近日志"),j.log||j.operational_logs||j.events]]){const d=node('details');d.open=title===BioPackI18n.t("验证与完成记录");d.append(node('summary',title),node('pre',typeof value==='string'?value:JSON.stringify(value||{},null,2)));target.append(d)}}
function renderFiles(job,result){state.lastFiles={job,result};const target=$('downloads');target.replaceChildren(node('h3',BioPackI18n.t("可导出文件")));for(const [scope,items] of [['result',result.artifacts||[]],['method',result.method_artifacts||[]]])for(const item of items){const row=node('div',undefined,'file');const name=node('span',item.name.split(/[\\/]/).pop(),'file-name');name.title=item.name;row.append(name);const b=node('button',BioPackI18n.t("下载"),'quiet');b.onclick=guarded(async()=>{const call=await invoke('result_export',{job_id:job,filename:item.name,scope});const a=node('a');a.href=call.result.url;a.download='';document.body.append(a);a.click();a.remove()});row.append(b);target.append(row)}}
async function loadProjects(selected){const projects=await api('/api/projects');$('project').replaceChildren(...projects.map(p=>{const o=node('option',p.title);o.value=p.id;return o}));if(!projects.length){state.project=null;$('project-title').textContent=BioPackI18n.t("开始一个研究项目");return}state.project=projects.some(p=>p.id==selected)?selected:projects[0].id;$('project').value=state.project;$('project-title').textContent=projects.find(p=>p.id===state.project).title;$('project-id').textContent=state.project;localStorage.setItem('biopack.project',state.project);state.method=null;state.job=null;state.lastFiles=null;state.selected.clear();$('downloads').replaceChildren();await loadSessions()}
async function loadSessions(selected){const sessions=await api(projectPath('/sessions'));$('session').replaceChildren(...sessions.map(s=>{const o=node('option',s.title);o.value=s.id;return o}));const saved=selected||localStorage.getItem('biopack.session.'+state.project);state.session=sessions.some(s=>s.id===saved)?saved:sessions[0]?.id||null;if(state.session){$('session').value=state.session;localStorage.setItem('biopack.session.'+state.project,state.session);await refresh()}}
function chosen(kind){return state.records.filter(r=>r.kind===kind&&state.selected.has(r.id)).map(reference)}
function interfaceConfiguration(mode='auto'){const raw=$('interface-json').value.trim();if(!raw)return {version:'1.0.0',mode,contracts:[]};let value;try{value=JSON.parse(raw)}catch(e){throw Error(BioPackI18n.t("标准接口配置必须是有效 JSON"))}if(!value||Array.isArray(value)||typeof value!=='object')throw Error(BioPackI18n.t("标准接口配置必须是 JSON 对象"));return value}
function inputs(){const request_refs=chosen('request');if(!request_refs.length)throw Error(BioPackI18n.t("请勾选标准请求 JSON 和其引用的输入文件"));return {request_refs,data_refs:chosen('input'),interfaces:interfaceConfiguration('defaults'),...(state.method?{interface_method_ref:reference(state.method)}:{})}}
async function connect(token){if(token){const r=await fetch('/api/session',{method:'POST',headers:{Authorization:'Bearer '+token}});if(!r.ok)throw Error(BioPackI18n.t("连接令牌无效"))}await loadProjects(localStorage.getItem('biopack.project'));$('login').hidden=true;$('workspace').hidden=false;$('connection').textContent=BioPackI18n.t("已连接 · 本地后台")}
$('connect-form').onsubmit=guarded(async()=>{await connect($('token').value);$('token').value=''});
$('project').onchange=guarded(()=>{if(state.project===$('project').value&&state.session)return;state.retryPlan=null;$('message').value='';return loadProjects($('project').value)});$('session').onchange=guarded(()=>{state.retryPlan=null;$('message').value='';return loadSessions($('session').value)});$('refresh').onclick=guarded(refresh);
let createKind='project';function createDialog(kind){createKind=kind;$('create-title').textContent=kind==='project'?BioPackI18n.t("新建研究项目"):BioPackI18n.t("新建任务会话");$('create-name').value='';$('create-dialog').showModal()}
$('new-project').onclick=()=>createDialog('project');$('new-session').onclick=guarded(()=>{projectPath();createDialog('session')});$('close-dialog').onclick=()=>$('create-dialog').close();$('close-record').onclick=()=>$('record-dialog').close();
$('create-form').onsubmit=guarded(async()=>{const title=$('create-name').value.trim();if(createKind==='project'){const p=await api('/api/projects',{title});await api('/api/projects/'+p.id+'/sessions',{title:BioPackI18n.t("研究任务")});await loadProjects(p.id)}else{const s=await api(projectPath('/sessions'),{title});await loadSessions(s.id)}$('create-dialog').close()});
$('material-kind').onchange=()=>{const k=$('material-kind').value;$('repository-fields').hidden=k!=='repository';$('file-fields').hidden=!['paper','request','input'].includes(k);$('text-fields').hidden=k!=='requirement'};
$('material-form').onsubmit=guarded(async()=>{const kind=$('material-kind').value,title=$('material-title').value.trim();if(['paper','input','request'].includes(kind)){if(!$('material-file').files.length)throw Error(BioPackI18n.t("请选择文件"));for(const f of $('material-file').files){const fd=new FormData();fd.append('file',f);const upload=await api(projectPath('/uploads'),fd);const r=await api(projectPath('/materials'),{kind,title:title||f.name,upload_id:upload.id});state.selected.add(r.id)}}else{const r=await api(projectPath('/materials'),{kind,title:title||(kind==='repository'?$('repo-url').value.split('/').pop():BioPackI18n.t("研究要求")),...(kind==='repository'?{url:$('repo-url').value,revision:$('revision').value}:{text:$('requirement').value})});state.selected.add(r.id)}await refresh()});
$('message-form').onsubmit=guarded(async()=>{const b=$('message-form').querySelector('button');b.disabled=true;try{const pinned=new Map((state.retryPlan?.refs||[]).map(r=>[r.id,r]));await invoke('agent_plan',{message:$('message').value,refs:state.records.filter(r=>state.selected.has(r.id)).map(r=>pinned.get(r.id)||reference(r)),...(state.retryPlan?{previous_job_id:state.retryPlan.job_id}:{})});$('message').value='';state.retryPlan=null}finally{b.disabled=false}});
$('search-form').onsubmit=guarded(async()=>{const r=await invoke('method_search',{query:$('method-query').value});const target=$('method-results');target.replaceChildren();for(const m of r.result.bundles||[]){const row=node('div',undefined,'record');row.append(node('strong',(m.organization?.title||m.default_title)+' · '+m.version),node('div',m.contract_id,'meta'));const image=node('div',m.tool_id+' · '+String(m.image_id||'').slice(0,22)+'…','meta');image.title=m.image_id||'';row.append(image);if(m.organization?.notes)row.append(node('p',m.organization.notes,'meta'));const button=node('button',BioPackI18n.t("固定此版本"),'secondary');button.onclick=guarded(async()=>{const c=await invoke('method_select',{entry_id:m.entry_id});state.method=c.result;renderMethod()});row.append(button);target.append(row)}target.append(node('p',`${BioPackI18n.t("已交付匹配 ")}${r.result.bundles?.length||0}${BioPackI18n.t(" 项；文献候选 ")}${r.result.literature_candidates?.length||0}${BioPackI18n.t(" 项（不代表可执行）。")}`,'muted'))});
$('check-inputs').onclick=guarded(()=>invoke('input_check',inputs()));$('run-method').onclick=guarded(()=>{if(!state.method)throw Error(BioPackI18n.t("请先固定方法版本"));return invoke('method_run',{...inputs(),method_ref:reference(state.method),runtime:$('runtime').value})});
$('find-experience').onclick=guarded(async()=>{if(!state.method)throw Error(BioPackI18n.t("请先选择方法"));const result=await invoke('experience_candidates',{method_ref:reference(state.method)});$('record-json').textContent=JSON.stringify(result.result,null,2);$('record-dialog').showModal()});
async function packageCall(tool){const source_refs=[...chosen('paper'),...chosen('repository')];if(!source_refs.length)throw Error(BioPackI18n.t("请勾选论文或仓库"));const goal=$('goal').value.trim();if(!goal)throw Error(BioPackI18n.t("请填写封装目标"));return invoke(tool,{source_refs,goal,interfaces:interfaceConfiguration(),environment_reuse:$('reuse-policy').value,request_refs:chosen('request'),data_refs:chosen('input'),...($('previous-job').value.trim()?{previous_job_id:$('previous-job').value.trim()}:{} )})}
$('discover').onclick=guarded(()=>packageCall('source_discover'));$('package').onclick=guarded(()=>packageCall('packaging_submit'));
$('retry-pending').onclick=guarded(async()=>{const key='biopack.pending.'+state.project+'.'+state.session;const pending=JSON.parse(localStorage.getItem(key)||'null');if(!pending)return;const payload=JSON.parse(pending.content);await invoke(payload.tool,payload.arguments)});
guarded(async()=>{const fragment=new URLSearchParams(location.hash.slice(1));const token=fragment.get('token');if(token)history.replaceState(null,'',location.pathname);await connect(token)})();
setInterval(async()=>{if(state.project&&state.session&&!document.hidden){$('retry-pending').hidden=!localStorage.getItem('biopack.pending.'+state.project+'.'+state.session);try{await refresh();$('connection').textContent=BioPackI18n.t("已连接 · 本地后台")}catch(e){$('connection').textContent=BioPackI18n.t("连接中断 · 重连只查询状态")}}},4000);


// Locale changes update presentation only: no tool call, submission, or form reset.
window.addEventListener('biopack:locale',()=>{
 if(!state.project)$('project-title').textContent=BioPackI18n.t("开始一个研究项目");
 renderRecords();renderConversation();renderJobs();renderMethod();
 if(state.lastFiles)renderFiles(state.lastFiles.job,state.lastFiles.result);
 if(state.job)showJob(state.job).catch(e=>notice(e.message));
 $('connection').textContent=BioPackI18n.t($('workspace').hidden?'正在连接':'已连接 · 本地后台');
 $('create-title').textContent=BioPackI18n.t(createKind==='project'?'新建研究项目':'新建任务会话');
});

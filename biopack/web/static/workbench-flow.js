/* Focused project workflow. Rendering never submits a model suggestion. */
'use strict';
function setPanel(name){
 if(!['conversation','prepare','execution'].includes(name))return;
 document.querySelectorAll('[data-panel]').forEach(b=>b.setAttribute('aria-selected',String(b.dataset.panel===name)));
 document.querySelectorAll('.workspace-panel').forEach(p=>p.hidden=p.id!=='panel-'+name);
 localStorage.setItem('biopack.workbench.panel',name);
}
document.querySelectorAll('[data-panel]').forEach(b=>b.addEventListener('click',()=>setPanel(b.dataset.panel)));
setPanel(localStorage.getItem('biopack.workbench.panel')||'conversation');
$('build-environment').onclick=guarded(()=>packageCall('environment_build'));
const toolNames={agent_plan:'任务对话',source_discover:'发现来源',packaging_submit:'完整接口封装',environment_build:'构建原方法环境',input_check:'检查输入',method_run:'执行分析'};
// Execution setup is available without pushing the current task below a large form.
const executionSetup=document.querySelector('#panel-execution .workflow');
if(executionSetup){const disclosure=node('details',undefined,'execution-setup');const title=node('summary');title.dataset.i18n='方法与执行';title.textContent=BioPackI18n.t('方法与执行');executionSetup.before(disclosure);disclosure.append(title,executionSetup)}
let detailFingerprint=null;
let jobsFingerprint=null;
let pendingRefresh=null;
const originalRefresh=refresh;
refresh=function(){
 const key=state.project+':'+state.session;
 if(pendingRefresh?.key===key)return pendingRefresh.promise;
 const promise=originalRefresh().finally(()=>{if(pendingRefresh?.promise===promise)pendingRefresh=null});
 pendingRefresh={key,promise};return promise;
};
function statusLabel(value){return BioPackI18n.t(({passed:'已通过',failed:'未通过',blocked:'待补充',partial:'部分完成',queued:'等待中',preparing:'等待中',running:'执行中',cancelled:'已取消',not_run:'未执行'})[value]||value)}
const originalRenderRecords=renderRecords;
renderRecords=function(){originalRenderRecords();$('selection-summary').textContent=BioPackI18n.t('已选材料')+' · '+state.records.filter(r=>state.selected.has(r.id)).length;document.querySelectorAll('#records input[type=checkbox]').forEach(box=>box.addEventListener('change',()=>{$('selection-summary').textContent=BioPackI18n.t('已选材料')+' · '+state.selected.size}));};
const originalInvoke=invoke;
invoke=async function(tool,args){const call=await originalInvoke(tool,args);if(call.job_id&&tool!=='agent_plan')setPanel('execution');return call;};
const originalRenderConversation=renderConversation;
renderConversation=function(){
 originalRenderConversation();
 for(const call of state.calls.filter(c=>!c.job_id&&c.result&&!['job_status','job_logs','artifact_list','result_export'].includes(c.tool)).slice(0,8).reverse()){
  const details=node('details',undefined,'tool-result');details.append(node('summary',BioPackI18n.t('查看工具结果')+' · '+(toolNames[call.tool]?BioPackI18n.t(toolNames[call.tool]):call.tool)),node('pre',JSON.stringify(call.result,null,2)));$('conversation').append(details);
 }
};
renderJobs=function(){
 const calls=state.calls.filter(c=>c.job_id);
 const fingerprint=JSON.stringify([state.project,state.session,state.job,BioPackI18n.locale,calls.map(c=>[c.job_id,c.tool,c.job?.status||c.status])]);
 // Preserve keyboard focus and an in-progress click across unchanged polls.
 if(jobsFingerprint===fingerprint)return;
 jobsFingerprint=fingerprint;
 const target=$('jobs');target.replaceChildren();
 for(const c of calls){
  const b=node('button',undefined,'job'+(state.job===c.job_id?' active':'')),status=c.job?.status||c.status;
  b.append(node('span',statusLabel(status),'status '+status),node('strong',BioPackI18n.t(toolNames[c.tool]||c.tool)),node('div',c.job_id.slice(0,12),'job-id'));b.title=c.job_id;
  b.onclick=guarded(async()=>{state.job=c.job_id;renderJobs();await showJob(c.job_id)});target.append(b);
 }
 if(!target.children.length)target.append(node('p',BioPackI18n.t('尚无执行任务'),'empty'));
};
showJob=async function(id){
 const project=state.project,j=await api(projectPath('/jobs/'+id));if(project!==state.project||id!==state.job)return;
 const fingerprint=JSON.stringify([project,id,BioPackI18n.locale,j.status,j.stage,j.summary,j.readiness,j.diagnostics,j.log,j.events,state.savedExperience?.key]);if(detailFingerprint===fingerprint)return;detailFingerprint=fingerprint;
 const opened=new Set([...$('job-detail').querySelectorAll('details[open]')].map(d=>d.querySelector('summary')?.textContent));
 if(state.lastFiles&&state.lastFiles.job!==id){state.lastFiles=null;$('downloads').replaceChildren()}
 const target=$('job-detail');target.replaceChildren(node('h2',statusLabel(j.status)),node('p',id,'job-id'));
 const error=j.summary?.error||j.state?.error;if(error)target.append(node('p',(error.code||'')+' · '+error.message,'plan-error'));
 const elapsed=j.summary?.console_elapsed_seconds;if(elapsed!==undefined)target.append(node('p',BioPackI18n.t('执行耗时 ')+elapsed.toFixed(1)+BioPackI18n.t(' 秒'),'meta'));
 const stages=node('div',undefined,'stage-list');
 function stage(title,status){const row=node('div',undefined,'stage-item');row.append(node('span',BioPackI18n.t(title)),node('strong',statusLabel(status||'not_run'),status));stages.append(row)}
 const readiness=j.readiness||j.diagnostics?.readiness;
 if(readiness){stage('来源核实',readiness.source);for(const cap of readiness.capabilities||[]){const detail=node('details');detail.append(node('summary',cap.name));const list=node('div',undefined,'stage-list');for(const [title,value] of [['标准接口',cap.interface],['原方法环境',cap.environment],['分析执行',cap.analysis],['原方法一致性',cap.fidelity]]){const row=node('div',undefined,'stage-item');row.append(node('span',BioPackI18n.t(title)),node('strong',statusLabel(value)));list.append(row)}detail.append(list);target.append(detail)}}
 const environments=j.state?.native_environments||j.summary?.native_environments||[];
 for(const env of environments){target.append(node('h3',env.id));stage('原方法环境',env.build?.status);stage('安装检查',env.installation?.status);stage('分析执行',env.scientific_analysis?.status);stage('标准接口',env.standard_interface?.status);if(env.error)target.append(node('p',env.error.message,'plan-error'))}
 if(stages.children.length)target.append(stages);
 const blockers=j.diagnostics?.blockers||[];
 if(blockers.length){target.append(node('h3',BioPackI18n.t('需要处理的条件')));for(const blocker of blockers){const box=node('div',undefined,'condition');box.append(node('strong',blocker.kind),node('p',blocker.detail||''),node('p',blocker.next_step||''));target.append(box)}
  if(blockers.some(b=>['needs_contract_extension','missing_assets','unsupported_task'].includes(b.kind))){const prepare=node('button',BioPackI18n.t('准备新的环境尝试'),'secondary');prepare.onclick=()=>{const call=state.calls.find(c=>c.job_id===id);if(call){state.selected=new Set((call.args.source_refs||[]).map(r=>r.id));$('goal').value=call.args.goal||'';$('previous-job').value=id;renderRecords()}setPanel('prepare');notice(BioPackI18n.t('原任务与失败记录保留。请核对材料和目标，再提交新尝试。'))};target.append(prepare)}
 }
 const controls=node('div',undefined,'actions wrap');
 if(active.has(j.status)){const cancel=node('button',BioPackI18n.t('取消任务'),'secondary');cancel.onclick=guarded(()=>invoke('job_cancel',{job_id:id}));controls.append(cancel)}
 else{const files=node('button',BioPackI18n.t('查看并导出结果'),'secondary');files.onclick=guarded(async()=>{const r=await invoke('artifact_list',{job_id:id});renderFiles(id,r.result)});const experience=node('button',BioPackI18n.t('保存经验依据'),'quiet');experience.onclick=guarded(()=>saveExperience(project,id));controls.append(files,experience)}
 target.append(controls);renderSavedExperience(target,project,id);
 for(const [title,value] of [['查看原始证据',j.summary],['最近日志',j.log||j.operational_logs||j.events]]){const details=node('details');details.append(node('summary',BioPackI18n.t(title)),node('pre',typeof value==='string'?value:JSON.stringify(value||{},null,2)));target.append(details)}
 target.querySelectorAll('details').forEach(d=>{d.open=opened.has(d.querySelector('summary')?.textContent)});
};

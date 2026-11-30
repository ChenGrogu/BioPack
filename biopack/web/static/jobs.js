'use strict';
let jobFingerprint='',jobsListFingerprint='',selectedJobPane='result',lastRenderedJob=null;
const evidenceQueries={};
function evidenceResults(result){
 if(!result)return '';
 return result.hits.length?result.hits.map(h=>`<details><summary>${esc(h.source_id)} · ${esc(h.file)}${h.page?' · 第 '+h.page+' 页':''} · ${h.line_start}–${h.line_end} 行</summary><p class="hint">固定快照：${esc(h.revision)} · ${esc(h.evidence_id.slice(0,18))}</p><pre>${esc(h.text)}</pre></details>`).join(''):'<p class="hint">该查询与版本范围内没有证据；没有自动改用其他版本。</p>';
}
function evidenceChecks(cap){
 const execution=cap.execution||{},states={passed:'通过',failed:'失败',blocked:'阻塞',not_run:'未执行'};
 const checks=[['实际输入',execution.input_preflight?.status||'not_run'],['构建与执行',execution.status||'not_run'],['原方法一致性',execution.fidelity||'not_run']];
 return `<p class="hint">${checks.map(([name,status])=>esc(name)+'：'+esc(states[status]||status)).join(' · ')}</p>`;
}
function relationshipResults(result){
 const nodes=new Map(result.nodes.map(n=>[n.id,n]));
 const kinds={source:'来源',capability:'能力',contract:'输入输出规范',asset:'资产要求',environment_requirements:'环境要求',validation_record:'实际记录',image:'镜像',evidence:'原文证据',usage:'主流用法'};
 const relations={implemented_by:'实现来源',proposes_contract:'提议匹配',requires_asset:'需要资产',declares_environment:'声明环境',has_validation_record:'具有记录',used_image:'使用镜像',uses_capability:'包含能力',contains:'包含证据'};
 const label=id=>{const n=nodes.get(id);return n?(kinds[n.kind]||n.kind)+'：'+(n.body.name||n.body.contract_id||n.body.capability_id||n.body.source_id||n.body.status||id):id;};
 return `<p class="hint">${result.integrity==='checksum_verified'?'关系记录校验值一致':'历史关系记录未保存独立校验值'}。连线记录主张、要求或实际记录，不代表科学验证通过。</p><ul>${result.edges.map(e=>`<li>${esc(label(e.source))} → <strong>${esc(relations[e.relation]||e.relation)}</strong> → ${esc(label(e.target))}</li>`).join('')}</ul>${result.truncated?'<p class="hint">仅显示当前数量上限内的关联。</p>':''}`;
}
function renderEvidencePanel(job,key){
 const panel=$('#job-contract-evidence'),plans=job['contract-plans'],index=job['evidence-index'];
 if(!panel||(!plans&&!index))return;
 const names={passed:'映射检查通过',needs_evidence:'缺少映射证据',incompatible:'接口含义冲突',not_run:'尚未检查'};
 const remembered=evidenceQueries[key]||{q:'',source:'',revision:''};
 panel.innerHTML=`<section class="diagnostic-panel"><h3>接口适配计划与证据</h3><p class="hint">映射基于原文与源码解释；实际数据检查、原方法一致性和容器运行分别验收。</p>${(plans?.capabilities||[]).map(c=>`<details><summary>${esc(c.capability_id)} · ${esc(names[c.assessment.status]||c.assessment.status)}</summary><p>${esc(c.contract_id||'尚未确定接口')}</p>${(c.assessment.missing||[]).map(x=>`<p class="hint">待核实：${esc(x)}</p>`).join('')}${(c.assessment.conflicts||[]).map(x=>`<p class="hint">${esc(x.field)}：接口要求 ${esc(x.contract_values.join(' / '))}；方法声明 ${esc(x.method_values.join(' / '))}</p>`).join('')}${c.plan?`<p class="hint">计划校验值：${esc(c.plan.plan_sha256)}</p>${c.plan.mapping.inputs.map(i=>`<p><strong>${esc(i.role)}</strong> → ${esc(i.method_argument)}<br><span class="hint">${esc(i.transformations.map(t=>t.operation+': '+t.reason).join('；'))}</span></p>`).join('')}`:''}</details>`).join('')}${index?`<form id="evidence-search"><p class="hint">已索引 ${index.sources} 个来源、${index.chunks} 段证据。检索只读，不调用模型。</p><label>查询论文或源码<input id="evidence-query" required maxlength="2000" value="${esc(remembered.q)}" placeholder="例如 counts normalization 或实际入口名"></label><label>来源 ID（可选）<input id="evidence-source" value="${esc(remembered.source)}"></label><label>限定版本或 commit（可选）<input id="evidence-revision" value="${esc(remembered.revision)}"></label><button type="submit" class="secondary">检索固定版本证据</button></form><div id="evidence-results" aria-live="polite">${evidenceResults(remembered.result)}</div>`:''}</section>`;
 panel.querySelectorAll('.diagnostic-panel>details').forEach((element,i)=>{
  const cap=plans.capabilities[i];element.querySelector('summary').insertAdjacentHTML('afterend',evidenceChecks(cap));
  element.insertAdjacentHTML('beforeend','<button type="button" class="secondary relationship-query">查看来源、环境与验收关联</button><div class="relationship-results" aria-live="polite"></div>');
  const button=element.querySelector('.relationship-query');button.onclick=async()=>{button.disabled=true;try{
   const params=new URLSearchParams({node:'capability:'+cap.capability_id,depth:1,limit:30});
   const result=await api('/jobs/'+key+'/relations?'+params);element.querySelector('.relationship-results').innerHTML=relationshipResults(result);
  }catch(e){notice(e.message);}finally{button.disabled=false;}};
 });
 const form=$('#evidence-search');if(!form)return;
 const remember=()=>{const s=evidenceQueries[key]||{};Object.assign(s,{q:$('#evidence-query').value,source:$('#evidence-source').value,revision:$('#evidence-revision').value});evidenceQueries[key]=s;return s;};
 form.oninput=remember;
 form.onsubmit=async event=>{event.preventDefault();const state=remember(),params=new URLSearchParams({q:state.q,limit:6});if(state.source)params.set('source',state.source);if(state.revision)params.set('revision',state.revision);const button=form.querySelector('button');button.disabled=true;try{state.result=await api('/jobs/'+key+'/evidence?'+params);if(activeJob===key&&$('#evidence-results'))$('#evidence-results').innerHTML=evidenceResults(state.result);}catch(e){notice(e.message);}finally{button.disabled=false;}};
}
const modeNames={package:'封装',classify:'识别',run:'分析',workflow:'流程'};
async function refreshJobs(){
 jobs=await api('/jobs');$('#job-count').textContent=jobs.length;
 if(!activeJob&&jobs.length)activeJob=jobs[0].id;
 const listFingerprint=JSON.stringify(jobs);if(listFingerprint!==jobsListFingerprint){jobsListFingerprint=listFingerprint;paintJobs();}if(activeJob)await renderJob(activeJob);
}
function paintJobs(){
 const query=$('#job-search').value.toLowerCase(),status=$('#job-status-filter').value,mode=$('#job-mode-filter').value;
 const shown=jobs.filter(j=>(!status||j.status===status)&&(!mode||j.payload.mode===mode)&&(!query||[j.title,j.id,j.payload.goal,...(j.contracts||[])].join(' ').toLowerCase().includes(query)));
 $('#job-filter-count').textContent=`${shown.length} 条记录`;
 $('#job-list').innerHTML=shown.length?shown.map(j=>`<button class="job-card ${j.id===activeJob?'selected':''}" data-job="${j.id}" aria-pressed="${j.id===activeJob}"><div class="job-card-head"><span>${modeNames[j.payload.mode]||'任务'}</span>${badge(j.status)}</div><h3>${esc(j.title||j.payload.goal||j.payload.tool_id)}</h3><div class="meta">${esc(new Date(j.created*1000).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}))} · ${j.id.slice(0,8)}</div></button>`).join(''):'<div class="empty-state"><p>没有符合条件的任务。</p></div>';
 $$('[data-job]').forEach(b=>b.onclick=()=>{activeJob=b.dataset.job;paintJobs();renderJob(activeJob).catch(e=>notice(e.message));});
}
for(const field of ['job-status-filter','job-mode-filter'])$('#'+field).onchange=paintJobs;
$('#job-search').oninput=paintJobs;
function chooseJobPane(name){selectedJobPane=name;$$('[data-job-pane]').forEach(p=>p.hidden=p.dataset.jobPane!==name);$$('[data-job-tab]').forEach(b=>{b.classList.toggle('active',b.dataset.jobTab===name);b.setAttribute('aria-pressed',String(b.dataset.jobTab===name));});}
async function artifactList(owner,target){
 const files=await api('/artifacts?'+new URLSearchParams({owner}));
 const groups=new Map();
 for(const f of files){const base=f.name.split('/').pop();const group=f.name.includes('validation-inputs/')?'样例请求与输入':(/\.(sif|tar)$/.test(base)||['run.py','README.md','bundle.json','interface.json'].includes(base))?'镜像与使用文件':/\.(h5ad|tsv|csv|bed)$/.test(base)?'分析结果':'运行证据与记录';if(!groups.has(group))groups.set(group,[]);groups.get(group).push(f);}
 const order=['镜像与使用文件','分析结果','样例请求与输入','运行证据与记录'];
 target.innerHTML=files.length?order.filter(k=>groups.has(k)).map(k=>`<details class="artifact-group" data-title="${esc(k)}" ${['镜像与使用文件','分析结果'].includes(k)?'open':''}><summary>${k}<span>${groups.get(k).length} 个文件</span></summary>${groups.get(k).map(f=>`<div class="artifact"><div><strong>${esc(f.name.split('/').pop())}</strong><small class="artifact-path">${esc(f.name)}</small><small>${size(f.size)}</small></div><button class="secondary" data-download="${esc(f.name)}" aria-label="下载 ${esc(f.name.split('/').pop())}">下载 ↓</button></div>`).join('')}</details>`).join(''):'<p class="hint">尚无可交付文件。实际产物生成后会显示在这里。</p>';
 target.querySelectorAll('[data-download]').forEach(b=>b.onclick=async()=>{b.disabled=true;try{const result=await api('/download-ticket?'+new URLSearchParams({owner,file:b.dataset.download}),{method:'POST'});const a=document.createElement('a');a.href=result.url;a.download='';document.body.append(a);a.click();a.remove();}catch(e){notice(e.message);}finally{b.disabled=false;}});
}
async function renderJob(key){
 const job=await api('/jobs/'+key);if(key!==activeJob)return;
 const fingerprint=JSON.stringify(job);if(lastRenderedJob===key&&fingerprint===jobFingerprint)return;
 jobFingerprint=fingerprint;
 const details=$('#job-detail'),same=lastRenderedJob===key,openTitles=same?[...details.querySelectorAll('details[open]')].map(x=>x.dataset.title):[];
 if(!same)selectedJobPane='result';lastRenderedJob=key;
 const summary=job.summary||{},error=summary.error,caps=job.classification?.capabilities||[],busy=['queued','running','cancelling','preparing'].includes(job.status);
 const title=caps.length?caps.map(c=>c.name||c.capability_id).join(' / '):job.payload.mode==='run'?'运行 '+(job.payload.tool_title||job.payload.tool_id):job.payload.mode==='workflow'?job.payload.goal:'来源封装任务';
 details.classList.remove('empty-detail');
 const matched=caps.filter(c=>c.status==='matched').length;
 const reuseItems=Object.values(job.state?.capabilities||{}).filter(c=>c.reuse?.status==='reused_capability');
 const capHtml=caps.length?caps.map(c=>`<article class="capability-row"><div><h3>${esc(c.name||c.capability_id)}</h3><p class="mono">${esc(c.contract_id||'尚未匹配公共接口')}</p><p class="hint">${esc(c.rationale||'')}</p></div>${badge(c.status==='matched'?'passed':'blocked')}</article>`).join(''):`<p class="hint">${job.payload.mode==='run'?'使用已登记的固定方法和接口。':'尚无能力识别记录。'}</p>`;
 details.innerHTML=`<header class="detail-heading"><div><p class="eyebrow">${modeNames[job.payload.mode]||'任务'} / ${key.slice(0,8)}</p><h2>${esc(title)}</h2></div>${badge(job.status)}</header>
 <p class="job-stage">${esc(busy?(stages[job.stage]||labels[job.status]):job.status==='passed'?(job.payload.mode==='classify'?'识别已完成，尚未构建镜像':'本次执行已完成'):labels[job.status]||job.status)}</p>
 <div class="job-metrics"><span><small>能力匹配</small><strong>${caps.length?matched+' / '+caps.length:'—'}</strong></span><span><small>模型响应</small><strong>${job.model_responses||0} 次</strong></span><span><small>执行耗时</small><strong>${summary.console_elapsed_seconds?Math.round(summary.console_elapsed_seconds)+' 秒':'见运行记录'}</strong></span></div>
 ${error?`<div class="error-panel"><strong>${esc(error.code)}</strong><p>${esc(error.message)}</p></div>`:''}
 <div class="detail-actions">${busy?'<button class="secondary danger" id="cancel-job">取消任务</button>':''}${!busy&&!['run','workflow'].includes(job.payload.mode)?'<button class="secondary" id="revise-job">补充或修订后重试</button>':''}${summary.delivery_status==='passed'?'<button class="primary" id="open-job-library">在镜像库查看 ↗</button>':''}</div>
 <nav class="detail-tabs" aria-label="任务详情分区"><button data-job-tab="result">结果与下载</button><button data-job-tab="sources">来源与接口</button><button data-job-tab="logs">过程与日志</button><button data-job-tab="raw">原始记录</button></nav>
 <section data-job-pane="result"><div class="result-note"><strong>${summary.delivery_status==='passed'?'已生成交付包':job.status==='passed'?'本次执行通过':'当前状态：'+(labels[job.status]||job.status)}</strong><p>${summary.delivery_status==='passed'?'通过接口测试的能力会自动归入镜像库。构建与实际运行的验证范围分别记录。':job.payload.mode==='classify'?'此任务只识别来源；不会产生分析结果或镜像。':'分析结果、镜像文件和证据分别列出；失败或取消的记录也会保留。'}</p></div><div id="job-artifacts"></div></section>
 <section data-job-pane="sources" hidden><h3 class="subheading">能力与公共接口</h3>${capHtml}<div id="job-contract-evidence"></div><div id="job-knowledge"></div><div id="job-diagnostics"></div><details data-title="goal"><summary>原始目标与输入</summary><p class="detail-goal">${esc(job.payload.goal||job.payload.tool_id)}</p><p class="hint">数据：${job.payload.validation==='builtin'?'内置小数据，来源见具体案例':'用户提交的标准请求与数据'}</p></details>${job.payload.selected_model?jsonDetails('本任务使用的模型',job.payload.selected_model):''}</section>
 <section data-job-pane="logs" hidden>${job.events?.length?`<ol class="event-timeline">${job.events.slice(-16).map(e=>`<li><strong>${esc(stages[e.stage]||e.stage||'执行事件')}</strong><span>${esc(e.capability||e.status||'')}</span></li>`).join('')}</ol>`:''}${job.model_usage?jsonDetails('模型调用与用量',job.model_usage):''}<details data-title="日志" open><summary>执行日志</summary><pre>${esc(job.log||'暂无工作进程输出；构建和模型日志按阶段保存。')}</pre></details>${job.operational_logs?.length?jsonDetails('最近构建与模型错误日志',job.operational_logs):''}</section>
 <section data-job-pane="raw" hidden><p class="hint">原始数据保留，便于追溯和导出。</p>${job.classification?jsonDetails('能力匹配与来源证据',job.classification):''}${job['environment-plan']?jsonDetails('环境与冲突处理',job['environment-plan']):''}${job.state?jsonDetails('构建、测试和修复记录',job.state):''}${job.workflow?jsonDetails('任务流程与节点结果',job.workflow):''}${jsonDetails('完整完成记录',summary)}${job.events?.length?jsonDetails('执行事件',job.events):''}</section>`;
 renderEvidencePanel(job,key);
 if(job.method_knowledge?.length){
   const knowledgeStatus={resolved:'已获取固定版本源码',already_supplied:'已关联提交的仓库',not_followed:'保留线索，未构建',blocked:'版本解析待解决',fetch_failed:'源码获取失败',paper_version_to_official_tag:'已核对官方版本',not_verified:'尚未核实',supplied_revision_conflict:'提交版本与论文冲突'};
 const link=(url,label)=>{try{const u=new URL(url);return u.protocol==='https:'?`<a href="${esc(u.href)}" target="_blank" rel="noopener noreferrer">${label} ↗</a>`:'';}catch{return '';}};
 $('#job-knowledge').innerHTML=`<section class="diagnostic-panel"><h3>论文方法 · 知识库与版本核对</h3><p class="hint">论文使用版本优先；知识库最新版不作为论文版本。仅引用或名称歧义的条目不会自动安装。</p>${job.method_knowledge.map(k=>`<details open><summary>${esc(k.paper_source_id)} · ${k.methods.filter(m=>m.role==='used_in_analysis').length} 个使用线索</summary>${k.methods.filter(m=>m.role==='used_in_analysis').map(m=>`<details class="knowledge-method" ${m.repository_status==='resolved'?'open':''}><summary><strong>${esc(m.method_name)}</strong> · 论文 ${esc(m.paper_versions.join(' / ')||'未明确版本')}</summary><p>知识库当前：${esc(m.latest_version||'未确认')}</p><p class="hint">${esc(knowledgeStatus[m.repository_status]||m.repository_status)} · ${esc(knowledgeStatus[m.version_alignment]||m.version_alignment)}${m.resolved_commit?' · commit '+esc(m.resolved_commit.slice(0,12)):''}</p><p>${link(m.official_docs_url,'官方文档')} ${link(m.code_url,'仓库')} ${link(m.resolved?.versioned_source_docs,'论文版本源码')}</p><details><summary>原文位置与缺口</summary>${m.evidence.map(e=>`<p class="hint">第 ${esc(e.page||'?')} 页 · ${esc(e.quote)}</p>`).join('')}${m.error?`<p>${esc(m.error.message||'提供的源码与论文声明版本存在冲突')}</p>`:''}<p>${esc(m.note)}</p></details></details>`).join('')}</details>`).join('')}</section>`;
 }
 if(job.diagnostics){const d=job.diagnostics;$('#job-diagnostics').innerHTML=`<section class="diagnostic-panel"><h3>${d.blockers.length?'待解决条件':'来源评估'}</h3><p>${esc(d.summary)}</p>${d.blockers.map(b=>`<article><strong>${esc(b.title)}</strong><p>${esc(b.next_step)}</p><details><summary>证据与原因</summary><p>${esc(b.detail)}</p></details></article>`).join('')}${d.repository_discovery?.length?`<details><summary>论文中的仓库链接追踪</summary>${d.repository_discovery.map(r=>`<p class="mono">${esc(r.url)} · ${esc(r.status)}</p>`).join('')}</details>`:''}</section>`;if(d.blockers.length&&!same)selectedJobPane='sources';}
 $$('[data-job-tab]').forEach(b=>b.onclick=()=>chooseJobPane(b.dataset.jobTab));chooseJobPane(selectedJobPane);
 if($('#revise-job'))$('#revise-job').onclick=()=>reviseJob(job).catch(e=>notice(e.message));
 if($('#cancel-job'))$('#cancel-job').onclick=async()=>{try{await api('/jobs/'+key+'/cancel',{method:'POST'});await refreshJobs();}catch(e){notice(e.message);}};
 if(reuseItems.length){const note=$('#job-detail .result-note');note.querySelector('strong').textContent='已复用现有镜像并完成新输入测试';note.querySelector('p').textContent=`${reuseItems.length} 个功能引用已有交付包，没有复制或重新导出镜像；本次重测记录与原镜像验证状态分别保留。`;}
 if($('#open-job-library'))$('#open-job-library').onclick=()=>{$('#library-search').value=caps.length===1?(caps[0].standard_tool_id||caps[0].capability_id):'';['domain','collection','task','state'].forEach(n=>$('#library-'+n).value='');showView('library');};
 await artifactList(key,$('#job-artifacts'));details.querySelectorAll('details').forEach(d=>{if(openTitles.includes(d.dataset.title))d.open=true;});
}

'use strict';
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const labels=BioPackI18n.dictionary({passed:"通过",failed:"失败",blocked:"阻塞",partial:"部分通过",not_run:"未执行",draft:'Draft',validated:'Validated',queued:"排队中",running:"运行中",cancelling:"正在取消",cancelled:"已取消",interrupted:"已中断",rejected:"输入被拒绝",preparing:"准备中"});
const badge = status => `<span class="badge ${esc(status)}">${esc(labels[status] || status)}</span>`;
const size = bytes => bytes > 1024**3 ? `${(bytes/1024**3).toFixed(2)} GiB` : bytes > 1024**2 ? `${(bytes/1024**2).toFixed(1)} MiB` : `${(bytes/1024).toFixed(1)} KiB`;
let token = sessionStorage.getItem('biopack-token') || '';
const viewNames=new Set(['new','jobs','library','catalog','data','advisor','model','connect']);
function requestedView(){const v=location.hash.startsWith('#view=')?new URLSearchParams(location.hash.slice(1)).get('view'):location.hash.slice(1);return viewNames.has(v)?v:null;}
function requestedJob(){
  const id=new URLSearchParams(location.hash.slice(1)).get('job');
  return /^[0-9a-f]{32}$/.test(id||'')?id:null;
}
const initialView=requestedView(), initialJob=initialView==='jobs'?requestedJob():null;
document.addEventListener('DOMContentLoaded',()=>{
  const raw=sessionStorage.getItem('biopack.packageReference');if(!raw)return;
  try{const reference=JSON.parse(raw);const goal=$('#goal');
    goal.value=[goal.value,reference.query,`Candidate method: ${reference.name}. Confirm the version against the supplied paper and pinned repository before building. Catalogue reference: ${reference.index}.`].filter(Boolean).join('\n');
    const input=$('.repo-row [name=repo]');if(input&&!input.value&&/^https:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/?$/.test(reference.code_url||''))input.value=reference.code_url;
    sessionStorage.removeItem('biopack.packageReference');
  }catch{}
});
const fragmentToken = new URLSearchParams(location.hash.slice(1)).get('token');
if (fragmentToken) { token = fragmentToken; sessionStorage.setItem('biopack-token', token); history.replaceState(null, '', location.pathname); }
let currentView = 'new', activeJob = initialJob, currentTool = null, catalog = [], papers = [], uploadCount = 0;
function syncViewHash(){
  // Persist just the view and job identity. Never restore an authentication fragment.
  const job=currentView==='jobs'&&activeJob?'&job='+encodeURIComponent(activeJob):'';
  const hash='#view='+currentView+job;
  if(location.hash!==hash)history.replaceState(null,'',location.pathname+hash);
}
let jobs = [], pollBusy = false, reusedValidation = null;
function notice(message) { $('#notice').textContent = message; $('#notice').hidden = !message; }
async function api(path, options={}) {
  const headers = {...options.headers};
  if (token) headers.Authorization=`Bearer ${token}`;
  if (options.body && !(options.body instanceof FormData)) { headers['Content-Type'] = 'application/json'; options.body = JSON.stringify(options.body); }
  const response = await fetch('/api'+path, {...options, headers});
  if (response.status === 401) { if (!$('#auth-dialog').open) $('#auth-dialog').showModal(); throw new Error(BioPackI18n.t("请连接本地服务")); }
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail || data));
  return data;
}
async function upload(file) {
  const body = new FormData(); body.append('file', file);
  return api('/uploads', {method:'POST', body});
}
async function uploadAll(files) { const result=[]; for (const file of files) result.push((await upload(file)).id); return result; }
function showView(view) {
  if(currentView!==view)window.scrollTo({top:0,behavior:'instant'});
  currentView=view;syncViewHash();
  $$('.view').forEach(el => el.hidden=el.id !== `view-${view}`);
  $$('.nav').forEach(el => el.classList.toggle('active', el.dataset.view===view));
  const titles={new:BioPackI18n.t("封装新方法"),jobs:BioPackI18n.t("任务与记录"),library:BioPackI18n.t("镜像库"),catalog:BioPackI18n.t("接口目录"),data:BioPackI18n.t("我的数据"),advisor:BioPackI18n.t("方法顾问"),model:BioPackI18n.t("大模型 API"),connect:BioPackI18n.t("编辑器接入")};
  $('#breadcrumb').textContent=BioPackI18n.t("工作区 / ")+titles[view];
  notice('');
  if (view==='jobs') return refreshJobs().catch(e=>notice(e.message));
  if (view==='library') renderLibrary().catch(e=>notice(e.message));
  if (view==='catalog') renderCatalog();
  if (view==='advisor') loadAdvisor().catch(e=>notice(e.message));
  if (view==='data') loadPreparationHistory().catch(e=>notice(e.message));
  if (view==='model') loadModelSettings().catch(e=>notice(e.message));
}
window.addEventListener('hashchange',()=>{
  const view=requestedView();
  if(view==='jobs')activeJob=requestedJob()||activeJob;
  if(view)showView(view);
});
$$('[data-view]').forEach(el=>el.addEventListener('click',()=>showView(el.dataset.view)));
$('.brand').addEventListener('click',e=>{e.preventDefault();showView('new');});
function renderPapers() {
  $('#paper-list').innerHTML=papers.map(p=>`<li><span>${esc(p.name)} · ${size(p.size)}</span><button type="button" data-paper="${esc(p.id)}${BioPackI18n.t("\" aria-label=\"移除 ")}${esc(p.name)}">×</button></li>`).join('');
  $$('[data-paper]').forEach(b=>b.onclick=()=>{papers=papers.filter(p=>p.id!==b.dataset.paper);renderPapers();});
}
async function addPapers(files) {
  uploadCount++; $('#submit-job').disabled=true;
  try { for (const file of files) { if (papers.length>=4) throw new Error(BioPackI18n.t("单个任务最多提交 4 篇 PDF")); if (!file.name.toLowerCase().endsWith('.pdf')) throw new Error(BioPackI18n.t("来源区域只接受 PDF")); papers.push(await upload(file)); renderPapers(); } notice(''); }
  catch(e) { notice(e.message); }
  finally { uploadCount--; $('#submit-job').disabled=uploadCount>0; $('#papers').value=''; }
}
$('#papers').onchange=e=>addPapers(e.target.files);
const drop=$('#dropzone');
['dragenter','dragover'].forEach(name=>drop.addEventListener(name,e=>{e.preventDefault();drop.classList.add('drag');}));
['dragleave','drop'].forEach(name=>drop.addEventListener(name,e=>{e.preventDefault();drop.classList.remove('drag');}));
drop.addEventListener('drop',e=>addPapers(e.dataTransfer.files));
$('#add-repo').onclick=()=>{ if ($$('.repo-row').length>=8) return; const row=document.createElement('div'); row.className='repo-row'; row.innerHTML=BioPackI18n.markup("<input name=\"repo\" type=\"url\" placeholder=\"https://github.com/organization/method\" aria-label=\"GitHub 仓库 URL\"><input name=\"revision\" placeholder=\"tag / commit\" aria-label=\"仓库版本\"><button type=\"button\" class=\"remove-repo icon-button\" aria-label=\"移除仓库\">×</button>"); $('#repositories').append(row); };
$('#repositories').addEventListener('click',e=>{ if(e.target.classList.contains('remove-repo')) {const row=e.target.closest('.repo-row'); if($$('.repo-row').length>1) row.remove(); else row.querySelectorAll('input').forEach(x=>x.value='');} });
const presets={annotation:BioPackI18n.t("我想使用这些来源里的细胞类型注释功能，输入为 scRNA h5ad。请核实真实入口和表达尺度，区分参考转移与预训练模型，准备必需资产。目标为 Linux CPU，分析运行时不能联网，生成标准接口的 Docker 归档和原生 SIF，并用小数据验证。"),atac:BioPackI18n.t("我想使用这些来源中适用于 scATAC 的降维功能，输入为已明确变换的 ATAC h5ad。请核实计数单位、TF–IDF 等预处理与真实算法，不重复变换。目标为 Linux CPU，运行时不能联网；生成统一接口的 Docker 和原生 SIF，并用小数据验证。"),bulk:BioPackI18n.t("我想使用这些来源中的 bulk RNA 差异表达功能，输入为原始 counts、样本设计、生物学重复及 contrast。请保留真实统计目标，核实模型能否估计指定效应，生成 Linux CPU 离线 Docker 和 SIF 镜像，并用小数据验证。")};
$$('[data-preset]').forEach(b=>b.onclick=()=>{$('#goal').value=presets[b.dataset.preset];$('#goal').focus();});
$('#validation').onchange=()=>$('#custom-data').hidden=$('#validation').value!=='uploaded';
$('#mode').onchange=()=>$('#submit-job').innerHTML=$('#mode').value==='classify'?BioPackI18n.markup("开始识别 <span>↗</span>"):BioPackI18n.markup("开始封装 <span>↗</span>");
$('#package-form').onsubmit=async e=>{
  e.preventDefault(); const button=$('#submit-job'); button.disabled=true; notice(BioPackI18n.t("正在准备提交…"));
  try {
    const repositories=$$('.repo-row').map(row=>({url:row.querySelector('[name=repo]').value.trim(),revision:row.querySelector('[name=revision]').value.trim()||'HEAD'})).filter(r=>r.url);
    const payload={mode:$('#mode').value,goal:$('#goal').value.trim(),repositories,pdf_ids:papers.map(p=>p.id),validation:$('#validation').value,environment_reuse:$('#environment-reuse').value,interfaces:await interfaceConfiguration()};
    if (payload.validation==='uploaded') {payload.request_ids=$('#request-files').files.length?await uploadAll($('#request-files').files):(reusedValidation?.request_ids||[]);payload.data_ids=$('#data-files').files.length?await uploadAll($('#data-files').files):(reusedValidation?.data_ids||[]);}
    const job=await api('/jobs',{method:'POST',body:payload}); activeJob=job.id; await showView('jobs');
  } catch(e) {notice(e.message);} finally {button.disabled=false;}
};
const stages={running_workflow:BioPackI18n.t("正在执行任务流程"),starting:BioPackI18n.t("正在启动独立工作进程"),resolving_sources:BioPackI18n.t("解析来源并固定版本"),classifying:BioPackI18n.t("分析真实入口、语义与接口候选"),generating_building_testing:BioPackI18n.t("生成适配器、构建与执行测试")};
function jsonDetails(title,value,open=false) {return `<details data-title="${esc(title)}" ${open?'open':''}><summary>${esc(title)}</summary><pre>${esc(JSON.stringify(value,null,2))}</pre></details>`;}
async function reviseJob(job) {
  const payload=job.payload;
  const configuration=payload.interfaces||{version:'1.0.0',mode:'auto',contracts:[]};$('#interface-mode').value=configuration.mode;$('#interface-description').value=configuration.description||'';$('#interface-definition').value=configuration.contracts?.length?JSON.stringify(configuration,null,2):'';
  const uploaded=await Promise.all((payload.pdf_ids||[]).map(id=>api('/uploads/'+id)));
  showView('new'); papers=uploaded;renderPapers();reusedValidation={request_ids:payload.request_ids||[],data_ids:payload.data_ids||[]};
  $('#goal').value=payload.goal;$('#mode').value=payload.mode;$('#mode').onchange();
  $('#environment-reuse').value=payload.environment_reuse||'compatible';
  $('#validation').value=payload.validation;$('#validation').onchange();
  $('#request-files').value='';$('#data-files').value='';
  $('#retained-inputs').textContent=payload.validation==='uploaded'?`${BioPackI18n.t("保留此次任务的 ")}${reusedValidation.request_ids.length}${BioPackI18n.t(" 份请求与 ")}${reusedValidation.data_ids.length}${BioPackI18n.t(" 个数据文件；重新选择文件会替换对应部分。")}`:'';
  const rows=$$('.repo-row');rows.slice(1).forEach(row=>row.remove());rows[0].querySelectorAll('input').forEach(x=>x.value='');
  (payload.repositories||[]).forEach((repo,index)=>{if(index)$('#add-repo').click();const row=$$('.repo-row')[index];row.querySelector('[name=repo]').value=repo.url;row.querySelector('[name=revision]').value=repo.revision||'HEAD';});
  notice(BioPackI18n.t("已保留原来的论文和输入。可以补充说明或仓库后重新提交；旧任务及其失败证据会保留。"));
  window.scrollTo({top:0,behavior:'smooth'});
}

async function interfaceConfiguration(){const result=await api('/interfaces/check',{method:'POST',body:{text:$('#interface-definition').value,mode:$('#interface-mode').value,description:$('#interface-description').value}});return result.configuration;}
$('#interface-file').onchange=async()=>{const file=$('#interface-file').files[0];if(!file)return;if(file.size>160000){notice(BioPackI18n.t("接口配置文件不能超过 160 KB"));return;}$('#interface-definition').value=await file.text();$('#interface-mode').value='custom';$('#interface-feedback').textContent=BioPackI18n.t("已导入；点击检查接口配置后查看字段与语义约束。");};
$('#check-interface').onclick=async()=>{try{const c=await interfaceConfiguration();$('#interface-feedback').textContent=`${BioPackI18n.t("配置检查通过 · ")}${c.contracts?.length||0}${BioPackI18n.t(" 个用户接口。新接口及方法兼容性将在任务中验证。")}`;}catch(e){$('#interface-feedback').textContent=BioPackI18n.t("配置未通过：")+e.message;}};
$('#download-interfaces').onclick=async()=>{try{const defaults=await api('/interfaces/defaults');const url=URL.createObjectURL(new Blob([JSON.stringify(defaults,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='biopack-interface-defaults.json';a.click();URL.revokeObjectURL(url);}catch(e){notice(e.message);}};
$('#refresh-jobs').onclick=()=>refreshJobs().catch(e=>notice(e.message));
$('#run-validation').onchange=()=>$('#run-upload').hidden=$('#run-validation').value!=='uploaded';
$('#run-form').onsubmit=async e=>{e.preventDefault();const button=e.target.querySelector('[type=submit]');button.disabled=true;try{const payload={mode:'run',tool_id:currentTool.tool_id,bundle_id:currentTool.entry_id,runtime:$('#run-runtime').value,validation:$('#run-validation').value};if(payload.validation==='uploaded'){payload.request_ids=await uploadAll($('#run-request').files);payload.data_ids=await uploadAll($('#run-data').files);}const job=await api('/jobs',{method:'POST',body:payload});activeJob=job.id;$('#run-dialog').close();await showView('jobs');}catch(e){$('#run-error').textContent=e.message;}finally{button.disabled=false;}};
$$('.dialog-close').forEach(b=>b.onclick=()=>b.closest('dialog').close());
function renderCatalog() {
  $('.nav[data-view=catalog] small').textContent=catalog.length;
  const query=$('#catalog-search').value.toLowerCase(), domain=$('#domain-filter').value;
  const filtered=catalog.filter(c=>JSON.stringify(c).toLowerCase().includes(query)&&(!domain||c.domains.includes(domain)));
  $('#catalog-count').textContent=`${filtered.length}${BioPackI18n.t(" 个 profiles")}`;
  $('#catalog-table').innerHTML=filtered.map(c=>`<tr><td><button class="text-button" data-contract="${esc(c.contract_id)}">${esc(c.contract_id)}</button><small>${esc(typeof c.name==='object'?(BioPackI18n.locale==='en'?(c.name.en||c.name.zh):(c.name.zh||c.name.en)):c.name)}</small></td><td>${esc(c.domains.join(' · '))}</td><td>${esc(c.priority)}</td><td>${badge(c.lifecycle)}</td></tr>`).join('');
  $$('[data-contract]').forEach(b=>b.onclick=async()=>{try{const data=await api('/contract?'+new URLSearchParams({contract_id:b.dataset.contract}));$('#spec-content').textContent=JSON.stringify(data,null,2);$('#spec-dialog').showModal();}catch(e){notice(e.message);}});
}
$('#catalog-search').oninput=renderCatalog;$('#domain-filter').onchange=renderCatalog;
let modelSettings=null;
function setModelLabel(value){const label=value.provider==='codex'?'Codex CLI'+(value.model?' · '+value.model:''):value.model||BioPackI18n.t("API 模型待配置");$('#active-model-label').textContent=label;$('#model-current-badge').textContent=BioPackI18n.t("当前 · ")+label;}
function modelModeChanged(){const apiMode=$('#llm-provider').value==='openai_compatible';$('#llm-api-fields').hidden=!apiMode;$('#llm-api-fields').disabled=!apiMode;$('#llm-api-advanced').hidden=!apiMode;$('#llm-codex-note').hidden=apiMode;$('#llm-name').required=apiMode;$('#llm-base-url').required=apiMode;$('#test-model').disabled=!apiMode;}
function showModelFeedback(status,message,details=''){const box=$('#model-feedback');box.hidden=false;box.dataset.status=status;box.innerHTML=`<strong>${esc(message)}</strong>${details?`<span>${esc(details)}</span>`:''}`;}
function applyModelSettings(value){
  modelSettings=value;setModelLabel(value);
  $('#llm-provider').value=value.provider;$('#llm-preset').innerHTML=value.presets.map(p=>`<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('');$('#llm-preset').value=value.preset;
  $('#llm-base-url').value=value.base_url;$('#llm-name').value=value.model;$('#llm-key').value='';
  $('#llm-key-status').textContent=value.has_api_key?BioPackI18n.t("已配置密钥；留空保留。切换 Base URL 时请重新填写对应密钥。"):BioPackI18n.t("尚未配置密钥；本机无认证服务可以留空。");
  $('#llm-response-mode').value=value.response_mode;$('#llm-max-calls').value=value.max_calls??'';$('#llm-timeout').value=value.timeout_seconds;$('#llm-max-tokens').value=value.max_output_tokens;$('#llm-token-field').value=value.token_limit_field;
  $('#model-storage-note').textContent=(value.storage==='windows_dpapi'?BioPackI18n.t("密钥由 Windows 当前用户加密保存在本机。"):BioPackI18n.t("密钥保存在本机权限为 0600 的文件中。"))+BioPackI18n.t("不会返回网页，也不会写入任务 YAML、模型提示词或镜像交付包。");modelModeChanged();
}
async function loadModelSettings(){applyModelSettings(await api('/model-settings'));$('#model-feedback').hidden=true;if(modelSettings.last_test)showModelFeedback(modelSettings.last_test.status,BioPackI18n.t("最近一次已保存配置的测试"),modelSettings.last_test.message);}
function modelPayload(){
  const value={provider:$('#llm-provider').value,preset:$('#llm-preset').value,base_url:$('#llm-base-url').value.trim(),model:$('#llm-name').value.trim(),response_mode:$('#llm-response-mode').value,max_calls:$('#llm-max-calls').value.trim()===''?null:Number($('#llm-max-calls').value),timeout_seconds:Number($('#llm-timeout').value),max_output_tokens:Number($('#llm-max-tokens').value),token_limit_field:$('#llm-token-field').value};
  if($('#llm-key').value.trim())value.api_key=$('#llm-key').value.trim();return value;
}
$('#llm-provider').onchange=modelModeChanged;
$('#llm-preset').onchange=()=>{const preset=modelSettings.presets.find(p=>p.id===$('#llm-preset').value);$('#llm-base-url').value=preset.base_url;$('#llm-key').value='';$('#llm-key-status').textContent=BioPackI18n.t("预设已更换，请填写对应服务的密钥与模型名。");};
$('#model-form').onsubmit=async e=>{e.preventDefault();const button=$('#save-model');button.disabled=true;try{const saved=await api('/model-settings',{method:'PUT',body:modelPayload()});applyModelSettings(saved);showModelFeedback('passed',BioPackI18n.t("配置已保存，后续新任务将使用此模型"),BioPackI18n.t("排队和运行中的任务继续使用提交时的配置。"));}catch(error){showModelFeedback('failed',BioPackI18n.t("保存失败"),error.message);}finally{button.disabled=false;}};
$('#test-model').onclick=async()=>{if(!$('#model-form').reportValidity())return;const button=$('#test-model');button.disabled=true;showModelFeedback('running',BioPackI18n.t("正在测试 API 连接…"),BioPackI18n.t("仅发送最小 JSON 请求，最多等待 30 秒。"));try{const result=await api('/model-settings/test',{method:'POST',body:modelPayload()});showModelFeedback(result.status,result.status==='passed'?BioPackI18n.t("连接测试通过"):BioPackI18n.t("连接测试未通过"),(result.code?result.code+' · ':'')+result.message+(result.elapsed_seconds!==undefined?' · '+result.elapsed_seconds+BioPackI18n.t(" 秒"):'')+(result.usage?BioPackI18n.t(" · 用量 ")+JSON.stringify(result.usage):''));}catch(error){showModelFeedback('failed',BioPackI18n.t("连接测试失败"),error.message);}finally{modelModeChanged();}};
$('#auth-form').onsubmit=async e=>{e.preventDefault();token=$('#auth-token').value.trim();await initialize();};
$('#connection-file').onchange=async e=>{
  try {
    const file=e.target.files[0];if(!file)return;
    if(file.size>16384)throw new Error(BioPackI18n.t("请选择本机的 connection.json 连接文件"));
    const connection=JSON.parse(await file.text());
    if(new URL(connection.url).origin!==location.origin||typeof connection.token!=='string'||connection.token.length<16)throw new Error(BioPackI18n.t("连接文件与当前地址不匹配，请使用启动器打开对应工作台"));
    token=connection.token;await initialize();
  }catch(error){$('#auth-error').textContent=error.message;}finally{e.target.value='';}
};
async function initialize() {try{
  if(token){await api('/session',{method:'POST'});token='';sessionStorage.removeItem('biopack-token');$('#auth-token').value='';}
  const [health,items]=await Promise.all([api('/health'),api('/catalog')]);catalog=items;$('#console-version').textContent='BIOPACK CONSOLE / '+health.version;$('.nav[data-view=catalog] small').textContent=items.length;setModelLabel(health.model);$('#docker-health').textContent=health.docker.status==='ready'?`Docker ${health.docker.version}${BioPackI18n.t(" · 就绪")}`:BioPackI18n.t("Docker 尚未就绪");$('#connection-status').textContent=BioPackI18n.t("本地服务已连接");$('#auth-error').textContent='';if($('#auth-dialog').open)$('#auth-dialog').close();notice('');const landingView=requestedView()||initialView;if(landingView!=='jobs')await refreshJobs();if(landingView)await showView(landingView);
}catch(e){$('#connection-status').textContent=BioPackI18n.t("连接待检查");$('#auth-error').textContent=e.message;notice(e.message);}}
setInterval(async()=>{if(pollBusy||document.hidden||$('#auth-dialog').open||currentView!=='jobs')return;pollBusy=true;try{await refreshJobs();}catch(e){notice(e.message);}finally{pollBusy=false;}},4000);
initialize();

// Repaint the active view from existing state. Never invoke an execution action.
window.addEventListener('biopack:locale',()=>{
 const fields=[...document.querySelectorAll('input,textarea,select')].map(e=>({e,value:e.value,checked:e.checked}));
 const titles={new:'封装新方法',jobs:'任务与记录',library:'镜像库',catalog:'接口目录',data:'我的数据',advisor:'方法顾问',model:'大模型 API',connect:'编辑器接入'};
 $('#breadcrumb').textContent=BioPackI18n.t('工作区 / '+titles[currentView]);
 if(currentView==='catalog')renderCatalog();
 if(currentView==='jobs'){paintJobs();if(activeJob)renderJob(activeJob).catch(e=>notice(e.message));}
 if(currentView==='library'){paintLibrary();renderWorkflows();}
 if(currentView==='advisor'&&advisorConversation)renderAdvisor();
 if(modelSettings)setModelLabel(modelSettings);
 // Existing input elements (including file lists) and selections stay untouched.
 for(const {e,value,checked} of fields)if(e.isConnected&&e.type!=='file'){e.value=value;if(e.type==='checkbox'||e.type==='radio')e.checked=checked;}
});

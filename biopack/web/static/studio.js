'use strict';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const uuid=()=>crypto.randomUUID().replaceAll('-','');
const state={locale:localStorage.getItem('biopack.studio.locale')||'en',connected:false,project:null,session:null,records:[],methods:[],conversation:null,conversion:null,inspection:null,upload:null,sidecar:null,polling:false};
const zh={sshSif:'仅使用 SIF（无需 Docker）',imageFormat:'镜像格式',dockerOnly:'仅 Docker',sifOnly:'仅 SIF · 直接构建',location:'运行位置',targetTitle:'运行位置与存储',local:'本机',remote:'远程服务器',storage:'工作区目录',sshHost:'SSH 主机',sshPort:'端口',resetPath:'使用默认目录',runExample:'运行示例',existingData:'使用已上传的数据',chooseUploaded:'选择已上传文件',useUploaded:'检查选定文件',sidecar:'CSV 元数据文件（可选）',companion:'CSV companion.h5ad（可选）',componentDownload:'下载离线转换组件',packaging:'镜像封装',suggestions:'方案建议',library:'镜像库',conversion:'数据转换',settings:'模型设置',connect:'连接本地工作台',connectHelp:'请使用启动器打开 BioPack，或输入本机 connection.json 中的连接令牌。',token:'连接令牌',connectButton:'连接',packageIntro:'导入论文或仓库，用自然语言说明需要的环境和分析功能。',newPackage:'新建封装',packageName:'封装项目',materials:'来源与数据',repository:'GitHub 仓库',revision:'版本 / 提交',add:'添加',uploadMaterials:'添加 PDF、输入数据或请求 JSON',requirements:'封装要求',goal:'你希望这个环境完成什么？',goalPlaceholder:'例如：使用这篇文章的方法分析 scRNA counts。输入 h5ad，目标为 Linux CPU，分析时不能联网。按所选格式生成镜像和使用说明，并用所附数据验证。',buildMode:'封装方式',standardBuild:'标准接口与数据验证',environmentBuild:'原软件环境',reuse:'已有环境',reuseCompatible:'优先复用兼容版本',reuseOff:'新建环境',buildHint:'目标为 Linux CPU，离线分析。模型生成实施方案，由你点击后开始构建。',build:'构建并验证',delivery:'构建与下载',noBuild:'构建进度和镜像下载将显示在这里。',cancel:'取消',diagnostics:'构建详情',suggestIntro:'描述你的数据和分析问题，查找适用方法，直接打开已有镜像。',question:'数据情况与分析目标',suggestPlaceholder:'例如：我有小鼠 scRNA 原始 counts，h5ad 格式，想做细胞类型注释，有带标签的参考数据，需要在 CPU 上运行。',recommend:'推荐方法',newConversation:'新建对话',libraryIntro:'查看已导入的基础镜像和已封装的方法。',searchMethod:'搜索方法',scene:'场景',all:'全部',function:'功能',convertIntro:'在 CSV、TSV、h5ad、RDS 和 QS 之间转换矩阵及元数据。',inspect:'检查数据',selectData:'选择数据文件',inspectHint:'选择文件后，在独立转换容器中检查结构。',conversionGoal:'转换要求（可选）',conversionPlaceholder:'例如：cell_id 是细胞 ID，sample 和 cell_type 是元数据，其余列是基因。请转成 h5ad，保留原始计数。',detectMapping:'智能识别字段映射',mapping:'确认转换规则',outputFormat:'输出格式',rObject:'R 输出对象',standardList:'矩阵与元数据列表',matrixLayer:'矩阵 / 层',assay:'Assay（R 对象）',axis:'输入矩阵方向',unknown:'尚未声明',obsFeatures:'细胞 / 样本 × 特征',featuresObs:'特征 × 细胞 / 样本',idColumn:'表格 ID 列',modality:'模态声明',scale:'数值尺度声明',fieldMapping:'列名及自定义对象映射',mappingJSON:'映射 JSON（固定模板字段）',mappingHelp:'宽表可设置 feature_columns 和 metadata_columns；自定义 R 列表可设置 matrix_key、obs_key 和 var_key。模型建议可修改后再执行。',allowOmissions:'允许忽略已列出的不支持转换的对象组件',conversionNotice:'保留数值和 ID，不做归一化或身份匹配。CSV 导出同时提供元数据和 companion.h5ad。',convert:'转换数据',convertedData:'转换结果',noConversion:'转换状态和文件将显示在这里。',recommendData:'推荐适用的方法',modelConnection:'模型连接',provider:'服务商',save:'保存',testConnection:'测试连接',close:'关闭',connected:'已连接',disconnected:'未连接',working:'正在处理…',saved:'已保存',noMethods:'暂无符合条件的方法。',inputs:'输入',outputs:'输出',usage:'使用代码',downloads:'镜像与文件下载',version:'版本',askUsage:'咨询其他用法',usageQuestion:'描述想用这个方法完成的分析',getCode:'生成使用说明',exampleRequest:'请求示例',copy:'复制代码',copied:'已复制',download:'下载',ready:'已完成',failed:'失败',blocked:'受阻',running:'运行中',queued:'排队中',cancelled:'已取消',interrupted:'已中断',notRun:'未执行',openImage:'打开已有镜像',packageMethod:'封装此方法',paper:'论文',docs:'官方文档',noFiles:'暂无可下载的镜像文件。',chooseSource:'请先添加论文或仓库。',chooseGoal:'请说明封装要求。',newTitle:'新建镜像封装',status:'状态',stage:'当前步骤',id:'编号',uploading:'正在上传…',confirmCancel:'取消当前任务？已有文件与记录会保留。',selectedMatrix:'选定矩阵',shape:'矩阵大小',columns:'列名',omissions:'不转换的组件',mappingReady:'映射已填入下方，请核对后执行。',keySaved:'已保存密钥；留空可继续使用。',keyMissing:'尚未保存此服务的密钥。',codeOnly:'以下代码供你在目标机器执行。打开此窗口不会运行分析。',nativeHelp:'其他主流用法可根据此镜像内的软件文档查询。',noSuggestions:'模型未返回适用方法，请补充数据条件。',openRequirement:'需要确认',inputSummary:'输入说明',outputSummary:'输出说明',requestHelp:'将示例中的数据路径、校验值和元数据改为你的实际输入。',localFallback:'当前使用本地目录结果；模型调用未通过。'};
const en={runExample:'Run example',existingData:'Use an uploaded file',chooseUploaded:'Choose an uploaded file',useUploaded:'Inspect selected file',sidecar:'CSV metadata file (optional)',companion:'CSV companion.h5ad (optional)',componentDownload:'Download offline conversion component',connected:'Connected',disconnected:'Not connected',working:'Working…',saved:'Saved',noMethods:'No matching methods yet.',inputs:'Inputs',outputs:'Outputs',usage:'Usage code',downloads:'Images & files',version:'Version',askUsage:'Ask about another workflow',usageQuestion:'Describe the analysis you want to run',getCode:'Generate usage instructions',exampleRequest:'Example request',copy:'Copy code',copied:'Copied',download:'Download',ready:'Completed',failed:'Failed',running:'Running',queued:'Queued',cancelled:'Cancelled',interrupted:'Interrupted',notRun:'Not run',openImage:'Open available image',packageMethod:'Package this method',paper:'Paper',docs:'Documentation',noFiles:'No image files available yet.',chooseSource:'Add a paper or repository first.',chooseGoal:'Describe your packaging requirements.',newTitle:'New image package',status:'Status',stage:'Current step',id:'ID',uploading:'Uploading…',confirmCancel:'Cancel this task? Existing files and records will be retained.',selectedMatrix:'Selected matrix',shape:'Matrix size',columns:'Columns',omissions:'Unmapped components',mappingReady:'The suggested mapping is filled in below. Review it before converting.',keySaved:'A key is saved. Leave this field blank to reuse it.',keyMissing:'No key has been saved for this service.',codeOnly:'Run this code on your target machine. Opening this view does not start an analysis.',nativeHelp:'Ask about other common workflows using the software documentation in this image.',noSuggestions:'No suitable methods were returned. Add more information about your data.',openRequirement:'To confirm',inputSummary:'Input specification',outputSummary:'Output specification',requestHelp:'Replace the example paths, checksums and metadata with your own inputs.',localFallback:'Showing local catalogue results; the model call did not pass.'};
$$('[data-t]').forEach(e=>en[e.dataset.t]??=e.textContent);Object.assign(en,{goalPlaceholder:'For example: use the method in this paper to analyse scRNA counts in h5ad. Target Linux CPU, no network during analysis. Export the selected image format with usage instructions, and validate with the attached data.',suggestPlaceholder:'For example: I have mouse scRNA raw counts in h5ad and a labelled reference. I want cell annotation on a CPU.',conversionPlaceholder:'For example: cell_id identifies cells; sample and cell_type are metadata. Other columns are genes. Convert to h5ad without changing raw counts.'});
Object.assign(zh,{sshPassword:'SSH 密码（可选）',sshPasswordHint:'留空使用 SSH 密钥'});
Object.assign(zh,{myMethods:'我的方法',publicImages:'基础镜像',downloadSettings:'下载设置',searchImage:'搜索镜像',imagePlaceholder:'方法、软件包或版本',imageDevice:'设备',transferring:'进行中',downloaded:'已下载',notDownloaded:'未下载',registrySource:'Docker Hub 下载源',mirrorPrefix:'自定义 HTTPS 前缀'});
en.imagePlaceholder='Method, package or version';
en.sshPasswordHint='Leave blank for SSH key login';
Object.assign(zh,buildHistory.zh);
Object.assign(en,buildHistory.en);
const t=k=>(state.locale==='zh-CN'?zh[k]:en[k])||en[k]||k;
function node(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e}
function clear(e){e.replaceChildren();return e}function notice(message){$('#notice').textContent=message;$('#notice').hidden=!message}
function link(text,href){const a=node('a',text);a.href=href.startsWith('/api/')?workspace.url(href):href;return a}
function safeLink(text,url){try{const u=new URL(url);if(!['https:','http:'].includes(u.protocol))return node('span',text);const a=link(text,u.href);a.target='_blank';a.rel='noopener noreferrer';return a}catch{return node('span',text)}}
function info(parent,label,value){const d=node('div',undefined,'info-row');d.append(node('span',label),node('span',String(value??'')));parent.append(d)}
function fail(e){notice(e.message||String(e));console.error(e)}
async function api(path,body,method){const options={credentials:'same-origin',method:method||(body===undefined?'GET':'POST'),headers:{}};if(body instanceof FormData)options.body=body;else if(body!==undefined){options.headers['Content-Type']='application/json';options.body=JSON.stringify(body)}const r=await fetch(workspace.url(path),options);
if([502,503].includes(r.status))workspace.offline();
const data=await r.json().catch(()=>({detail:r.statusText}));if(!r.ok)throw new Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail||data));return data}
function action(id,fn){$(id).addEventListener('click',async e=>{e.preventDefault();const b=e.currentTarget;b.disabled=true;notice('');try{await fn(e)}catch(x){fail(x)}finally{b.disabled=false;syncBusy()}})}
function syncBusy(){const active=x=>x&&['queued','running','preparing','cancelling'].includes(x.status);$('#build').disabled=!state.session||!!active(state.lastJob);for(const id of ['#convert','#plan-conversion'])if(active(state.lastConversion))$(id).disabled=true;}
function form(id,fn){$(id).addEventListener('submit',async e=>{e.preventDefault();const b=e.submitter;b.disabled=true;notice('');try{await fn()}catch(x){fail(x)}finally{b.disabled=false;syncBusy()}})}
function setLanguage(){formatHint();workspace.label();document.documentElement.lang=state.locale;$$('[data-t]').forEach(e=>e.textContent=t(e.dataset.t));$$('[data-placeholder]').forEach(e=>e.placeholder=t(e.dataset.placeholder));$('#language').textContent=state.locale==='en'?'中文':'English';$('#connection-state').textContent=t(state.connected?'connected':'disconnected');route();if(state.connected){const opt=$('#conversion-existing option[value=""]');if(opt)opt.textContent=t('chooseUploaded');const all=$('#task-filter option[value=""]');if(all)all.textContent=t('all');if(state.settings)modelFields();renderMaterials();renderMethods();if(state.lastConversation)renderConversation(state.lastConversation);if(state.lastInspection)renderInspection(state.lastInspection);if(state.lastConversion)renderConversion(state.lastConversion);if(state.lastJob)renderJob(state.lastJob)}}
function route(){const parts=location.hash.slice(1).split('/');const page=['packaging','builds','suggestions','library','conversion','settings'].includes(parts[0])?parts[0]:'packaging';$$('.page').forEach(e=>e.hidden=e.id!==page||!state.connected);$$('nav a').forEach(a=>a.classList.toggle('active',a.hash==='#'+page));$('#page-title').textContent=t(page);imageMarket.route(page,parts[1]);buildHistory.route(page,parts[1],parts[2]);if(page==='library'&&parts[1]&&parts[2]&&state.librarySelection!==location.hash){state.librarySelection=location.hash;if(state.methodsLoaded)renderMethods()}else if(page!=='library'||!parts[2])state.librarySelection=null;if(page==='library'&&parts[1]&&parts[1]!=='base-images')setTimeout(()=>{$(`[data-method="${CSS.escape(parts[1])}"]`)?.setAttribute('open','');$(`[data-method="${CSS.escape(parts[1])}"]`)?.scrollIntoView({block:'nearest'})},0)}
window.addEventListener('hashchange',event=>{if(!event.oldURL.includes('#builds')||!event.newURL.includes('#builds'))window.scrollTo(0,0);route()});action('#language',async()=>{state.locale=state.locale==='en'?'zh-CN':'en';localStorage.setItem('biopack.studio.locale',state.locale);setLanguage()});
async function connect(token){if(token){const r=await fetch('/api/session',{method:'POST',headers:{Authorization:'Bearer '+token},credentials:'same-origin'});if(!r.ok)throw Error(t('disconnected'))}await workspace.start();state.connected=true;notice('');$('#connection').hidden=true;$('#token').value='';$('#connection-state').textContent=t('connected');route();await Promise.all([loadProjects(),loadMethods(),loadSettings(),loadComponent(),loadConversionInputs()]);await restoreConversion();if(state.conversation)await pollConversation();}
form('#connect-form',()=>connect($('#token').value.trim()));
async function newProject(){const p=await api('/api/projects',{title:t('newTitle')+' '+new Date().toLocaleString(state.locale)});await api(`/api/projects/${p.id}/sessions`,{title:'Packaging'});workspace.storage.setItem('biopack.studio.project',p.id);await loadProjects(p.id)}
async function loadProjects(preferred){const projects=await api('/api/projects');if(!projects.length)return newProject();const picker=clear($('#project-picker'));projects.forEach(p=>{const o=node('option',p.title);o.value=p.id;picker.append(o)});picker.value=preferred||workspace.storage.getItem('biopack.studio.project')||projects[0].id;if(!picker.value)picker.value=projects[0].id;await chooseProject(picker.value)}
async function chooseProject(id){state.project=id;state.records=[];state.session=null;state.lastJob=null;$('#package-diagnostics').hidden=true;clear($('#package-log'));clear($('#package-downloads'));clear($('#package-status'));$('#cancel-build').hidden=true;$('#build').disabled=true;workspace.storage.setItem('biopack.studio.project',id);const sessions=await api(`/api/projects/${id}/sessions`);if(state.project!==id)return;const session=sessions[0]?.id||(await api(`/api/projects/${id}/sessions`,{title:'Packaging'})).id;if(state.project!==id)return;state.session=session;$('#package-goal').value=workspace.storage.getItem('biopack.studio.goal.'+id)||'';const records=await api(`/api/projects/${id}/records`);if(state.project!==id)return;state.records=records;renderMaterials();await pollPackage();syncBusy()}
$('#project-picker').addEventListener('change',()=>chooseProject($('#project-picker').value).catch(fail));action('#new-project',newProject);$('#package-goal').addEventListener('input',()=>workspace.storage.setItem('biopack.studio.goal.'+state.project,$('#package-goal').value));
function renderMaterials(){const list=clear($('#materials'));state.records.filter(r=>['paper','repository','input','request'].includes(r.kind)).forEach(r=>{const li=node('li');li.append(node('strong',r.title),node('span',r.kind+(r.kind==='repository'&&r.body?.revision?' · '+r.body.revision:'')));list.append(li)})}
async function material(value){await api(`/api/projects/${state.project}/materials`,value);state.records=await api(`/api/projects/${state.project}/records`);renderMaterials()}
form('#repository-form',async()=>{await material({kind:'repository',title:$('#repository').value.split('/').filter(Boolean).pop(),url:$('#repository').value.replace(/\/$/,''),revision:$('#revision').value});$('#repository').value='' });
$('#material-files').addEventListener('change',async()=>{const input=$('#material-files');input.disabled=true;try{for(const f of input.files){const fd=new FormData();fd.append('file',f);const u=await api(`/api/projects/${state.project}/uploads`,fd);const ext=f.name.split('.').pop().toLowerCase();await material({kind:ext==='pdf'?'paper':ext==='json'?'request':'input',title:f.name,upload_id:u.id})}input.value=''}catch(e){fail(e)}finally{input.disabled=false}});
const ref=r=>({id:r.id,version:r.version});
async function call(tool,args,requestId=uuid()){return api(`/api/projects/${state.project}/calls`,{session_id:state.session,request_id:requestId,tool,arguments:args})}
function formatHint(){
  const format=$('#image-format').value, zh=state.locale==='zh-CN';
  $('#reuse-field').hidden=format==='sif';
  $('#reuse').disabled=format==='sif';
  const hints={
    sif:zh?'从源码直接生成 image.sif 和 Apptainer.def。运行位置需有 Apptainer 或 SingularityCE，支持无特权构建。无需 Docker。':'Build image.sif from source with Apptainer.def. Requires rootless Apptainer or SingularityCE on the selected host. No Docker required.',
    docker:zh?'生成 Docker 镜像归档和 Dockerfile，跳过 SIF 转换。':'Export the Docker archive and Dockerfile without SIF conversion.',
    both:zh?'先构建 Docker 镜像，再转换为 SIF。可下载 Dockerfile、Apptainer.def 和构建所需文件。':'Build Docker first, then convert to SIF. Download Dockerfile, Apptainer.def and the build context.'
  };
  $('#format-hint').textContent=hints[format];
}
$('#image-format').addEventListener('change',formatHint);
formatHint();
action('#build',async()=>{const sources=state.records.filter(r=>['paper','repository'].includes(r.kind));if(!sources.length)throw Error(t('chooseSource'));if(!$('#package-goal').value.trim())throw Error(t('chooseGoal'));const payload={source_refs:sources.map(ref),request_refs:state.records.filter(r=>r.kind==='request').map(ref),data_refs:state.records.filter(r=>r.kind==='input').map(ref),goal:$('#package-goal').value,interfaces:{version:'1.0.0',mode:'auto',contracts:[]},image_format:$('#image-format').value,environment_reuse:$('#image-format').value==='sif'?'off':$('#reuse').value};const pendingKey='biopack.studio.pending.'+state.project+'.'+$('#build-mode').value;let pending=JSON.parse(workspace.storage.getItem(pendingKey)||'null');if(!pending||JSON.stringify(pending.payload)!==JSON.stringify(payload)){pending={id:uuid(),payload};workspace.storage.setItem(pendingKey,JSON.stringify(pending))}await call($('#build-mode').value,payload,pending.id);workspace.storage.removeItem(pendingKey);await pollPackage()});
async function pollPackage(){if(!state.project)return;const id=state.project;const calls=await api(`/api/projects/${id}/calls`);if(id!==state.project)return;const c=calls.find(x=>['packaging_submit','environment_build'].includes(x.tool));if(!c?.job_id){state.lastJob=null;$('#package-status').textContent=t('noBuild');clear($('#package-downloads'));$('#cancel-build').hidden=true;return}const job=await api(`/api/projects/${id}/jobs/${c.job_id}`);if(id!==state.project)return;state.lastJob=job;renderJob(job);const files=await api('/api/artifacts?owner='+encodeURIComponent(c.job_id));if(id===state.project&&state.lastJob?.id===c.job_id)await downloads($('#package-downloads'),c.job_id,files)}
function renderJob(job){const area=clear($('#package-status'));area.classList.remove('empty');area.append(node('div',t(job.status)||job.status,'status-line'));info(area,t('stage'),job.stage||job.summary?.stage||'—');info(area,t('id'),job.id);if(job.summary?.error)area.append(node('p',typeof job.summary.error==='string'?job.summary.error:[job.summary.error.code,job.summary.error.message].filter(Boolean).join(' · '),'error'));if(['blocked','failed'].includes(job.status)){for(const c of Object.values(job.summary?.capabilities||{})){if(c.error)area.append(node('p',[c.error.code,c.error.message].filter(Boolean).join(' · '),'error'));else if(c.reason)area.append(node('p',c.reason,'error'))}for(const c of job.classification?.capabilities||[]){const a=c.contract_assessment;if(a?.missing?.length)area.append(node('p',(state.locale==='en'?'Missing source evidence: ':'缺少来源证据：')+a.missing.join(', '),'error'));else if(a?.conflicts?.length)area.append(node('p',(state.locale==='en'?'Interface mismatch: ':'接口条件不符：')+a.conflicts.map(x=>x.field).join(', '),'error'));}}const active=['queued','running','preparing','cancelling'].includes(job.status);$('#cancel-build').hidden=!active;$('#build').disabled=active;$('#package-diagnostics').hidden=false;$('#package-log').textContent=typeof job.log==='string'?job.log:JSON.stringify({summary:job.summary,log:job.log,events:job.events},null,2)}
action('#cancel-build',async()=>{if(confirm(t('confirmCancel')))await call('job_cancel',{job_id:state.lastJob.id});await pollPackage()});
const deliveryFile=n=>/\.(sif|tar|zip)$|(?:^|\/)(Dockerfile|Apptainer\.def|README\.md|CONVERSION\.md|INPUT_OUTPUT\.md|input-output-specification\.json|run(?:-formats)?\.py|convert\.py|conversion\.json|bundle\.json|interface\.json|run-slurm\.sh|conversion-runtime\.json)$|(?:^|\/)example[^/]*\//i.test(n);
function size(n){return n>1073741824?(n/1073741824).toFixed(2)+' GiB':n>1048576?(n/1048576).toFixed(1)+' MiB':(n/1024).toFixed(1)+' KiB'}
async function downloads(parent,owner,files,all=false,heading=t('downloads')){clear(parent);if(!all)files=files.filter(f=>deliveryFile(f.name)||f.name.includes('/conversion/')||f.name.startsWith('conversion/'));if(!files.length)return;if(heading)parent.append(node('h3',heading));const list=node('div',undefined,'download-list');files.forEach(f=>{const a=link(f.name,'#');a.append(node('small',size(f.size)));a.addEventListener('click',async e=>{e.preventDefault();try{const ticket=await api('/api/download-ticket?'+new URLSearchParams({owner,file:f.name}),{});const download=link('',ticket.url);download.download=f.name.split('/').pop();document.body.append(download);download.click();download.remove()}catch(x){fail(x)}});list.append(a)});parent.append(list)}
async function loadMethods(){state.methods=await api('/api/methods');state.methodsLoaded=true;const filter=$('#task-filter'),value=filter.value;clear(filter);const all=node('option',t('all'));all.value='';filter.append(all);[...new Set(state.methods.flatMap(m=>m.tasks))].sort().forEach(x=>{const o=node('option',x.replaceAll('_',' '));o.value=x;filter.append(o)});filter.value=value;renderMethods()}
function methodTitle(m){return m.organization?.title||m.default_title||m.identity.split('/').pop()}
function matchesMethod(m, query) {
  const images=(m.base_images||[]).flatMap(item=>[item.name,item.package,item.device,item.version,item.repository,item.tag,item.description]);
  return [methodTitle(m),m.identity,...m.tasks,...images].join(' ').toLowerCase().includes(query);
}
function renderMethods(){const open=new Set($$('#method-list details[open]').map(x=>x.dataset.method));const list=clear($('#method-list'));const q=$('#method-search').value.toLowerCase(),scene=$('#scene-filter').value,task=$('#task-filter').value;const methods=state.methods.filter(m=>(!q||matchesMethod(m,q))&&(!scene||m.domains.includes(scene))&&(!task||m.tasks.includes(task)));if(!methods.length)list.append(node('p',t('noMethods'),'empty'));for(const m of methods){const d=node('details',undefined,'method');d.dataset.method=m.method_id;const summary=node('summary');summary.append(node('span',methodTitle(m),'method-title'));const tags=node('div',undefined,'tags');
if(m.base_images?.length) tags.append(node('span',(state.locale==='zh-CN'?'基础镜像':'Base image')+' · '+[...new Set(m.base_images.map(item=>item.device))].join(' / '),'tag imported-image'));
[...m.domains,...m.tasks].forEach(x=>tags.append(node('span',x.replaceAll('_',' '),'tag')));summary.append(tags);d.append(summary);const body=node('div',undefined,'method-body');d.append(body);d.addEventListener('toggle',()=>{if(d.open&&!body.hasChildNodes())methodBody(m,body).catch(fail)});list.append(d);if(open.has(m.method_id)||location.hash.split('/').slice(0,2).join('/')==='#library/'+m.method_id)d.open=true}route()}
$$('#method-search,#scene-filter,#task-filter').forEach(e=>e.addEventListener(e.tagName==='INPUT'?'input':'change',renderMethods));
function inputBox(c){const box=node('div',undefined,'io');box.append(node('h3',t('inputs')));for(const input of c.usage.inputs||[]){const p=c.usage.input_schema?.properties?.[input.role]?.properties||{};box.append(node('strong',input.role),node('p',input.type||''));for(const key of ['format','axis','scale','layer','observation_unit']){const v=p[key];if(v&&(v.const!==undefined||v.enum))info(box,key,v.const??v.enum.join(', '));}}return box}
function outputBox(c){const box=node('div',undefined,'io');box.append(node('h3',t('outputs')));for(const [role,v]of Object.entries(c.usage.outputs||{})){box.append(node('strong',v.filename||role));info(box,'Format',v.format||'');info(box,state.locale==='en'?'Meaning':'含义',v.semantic_type||v.unit||'');if(v.fields||v.columns)box.append(node('p',(v.fields||Object.keys(v.columns)).join(', ')));}return box}
function describe(value){if(typeof value==='string')return value;if(Array.isArray(value))return value.map(describe).join('; ');if(!value)return '';return value.description||value.meaning||value.role||value.name||JSON.stringify(value)}
function ioBox(title,value){const box=node('div',undefined,'io');box.append(node('h3',title));const ul=node('ul');if(Array.isArray(value))value.forEach(v=>ul.append(node('li',describe(v))));else if(value&&typeof value==='object')Object.entries(value).forEach(([k,v])=>ul.append(node('li',k+': '+describe(v))));else ul.append(node('li',describe(value)));box.append(ul);return box}
async function methodBody(m,body){clear(body);imageMarket.methodImages(m,body);const caps=m.capabilities;if(!caps.length)return;const label=node('label');label.append(node('span',t('version')));const pick=node('select');caps.forEach((c,i)=>{const o=node('option',(c.usage.name?.[state.locale==='en'?'en':'zh']||c.contract_id)+' · '+(c.software_version||c.version));o.value=i;pick.append(o)});const requested=location.hash.split('/')[2];const index=caps.findIndex(c=>c.entry_id===requested);if(index>=0)pick.value=String(index);label.append(pick);body.append(label);const detail=node('div');body.append(detail);const render=async()=>{const c=caps[Number(pick.value)];clear(detail);const boxes=node('div',undefined,'form-grid');boxes.append(inputBox(c),outputBox(c));detail.append(boxes);const actions=node('div',undefined,'actions');const use=node('button',t('usage'));use.addEventListener('click',()=>showUsage(m,c));actions.append(use);detail.append(actions);if(c.example_available)exampleAction(actions,detail,c);const custom=node('form');const lab=node('label');lab.append(node('span',t('askUsage')));const question=node('textarea');question.placeholder=t('usageQuestion');question.rows=3;question.required=true;lab.append(question);const submit=node('button',t('getCode'),'secondary');custom.append(lab,submit);custom.addEventListener('submit',async e=>{e.preventDefault();submit.disabled=true;try{await askUsage(m,c,question.value)}catch(x){fail(x)}finally{submit.disabled=false}});detail.append(node('p',t('nativeHelp'),'hint'),custom);const dl=node('div');detail.append(dl);const files=await api('/api/artifacts?owner=entry:'+c.entry_id);await downloads(dl,'entry:'+c.entry_id,files)};pick.addEventListener('change',()=>render().catch(fail));await render()}
function exampleAction(actions,detail,capability){
  const key='biopack.studio.example.'+capability.entry_id;
  const button=node('button',t('runExample'),'secondary');
  const result=node('div',undefined,'example-result');
  const cancel=node('button',t('cancel'),'secondary danger');
  cancel.hidden=true;
  actions.append(button,cancel);
  detail.append(result);
  async function refresh(){
    const id=workspace.storage.getItem(key);
    if(!id||!detail.contains(result))return;
    const job=await api('/api/jobs/'+id);
    const active=['queued','running','preparing','cancelling'].includes(job.status);
    button.disabled=active;
    cancel.hidden=!active;
    result.textContent=t('runExample')+(capability.image_format==='sif'?' · SIF · ':' · Docker · ')+t(job.status==='passed'?'ready':job.status)+' · '+job.id.slice(0,8);
    if(job.summary?.error)result.append(node('p',job.summary.error.message||job.summary.error,'error'));
    if(active)setTimeout(()=>refresh().catch(fail),3000);
    else if(job.status==='passed'){
      const area=node('div');
      result.append(area);
      await downloads(area,id,await api('/api/artifacts?owner='+id),true);
    }
  }
  button.addEventListener('click',async()=>{
    button.disabled=true;
    try{
      const job=await api('/api/jobs',{mode:'run',bundle_id:capability.entry_id,runtime:capability.image_format==='sif'?(capability.validation?.singularity==='passed'?'singularity':'apptainer'):'docker'});
      workspace.storage.setItem(key,job.id);
      await refresh();
    }catch(error){button.disabled=false;fail(error)}
  });
  cancel.addEventListener('click',async()=>{
    if(confirm(t('confirmCancel'))){
      try{await api('/api/jobs/'+workspace.storage.getItem(key)+'/cancel',{})}catch(error){fail(error)}
    }
  });
  refresh().catch(fail);
}
function code(parent,title,value){parent.append(node('h3',title));const p=node('pre');p.append(node('code',typeof value==='string'?value:JSON.stringify(value,null,2)));parent.append(p);const b=node('button',t('copy'),'secondary');b.addEventListener('click',async()=>{await navigator.clipboard.writeText(p.textContent);b.textContent=t('copied')});parent.append(b)}
function showUsage(m,c){$('#usage-title').textContent=methodTitle(m);const content=clear($('#usage-content'));content.append(node('p',t('codeOnly'),'hint'));if(c.image_format!=='sif')code(content,'Docker','python3 run.py --request /data/job.json --output /results/run1 --runtime docker');if(c.has_sif){code(content,'Singularity / Apptainer','python3 run.py --request /data/job.json --output /results/run2 --runtime singularity\npython3 run.py --request /data/job.json --output /results/run3 --runtime apptainer');code(content,'Slurm','sbatch run-slurm.sh /bundle/bundle.json /data/job.json /results/run4 singularity')}if(c.usage.example_request){content.append(node('p',t('requestHelp'),'hint'));code(content,t('exampleRequest'),c.usage.example_request)}$('#usage-dialog').showModal()}
async function askUsage(m,c,question){const row=await api(`/api/methods/${m.method_id}/usage-questions`,{request_id:uuid(),entry_id:c.entry_id,question,locale:state.locale});$('#usage-title').textContent=methodTitle(m);const area=clear($('#usage-content'));area.append(node('p',t('working')));$('#usage-dialog').showModal();const poll=async()=>{const r=await api('/api/method-usage/'+row.id);if(['queued','running'].includes(r.status)){setTimeout(()=>poll().catch(fail),3000);return}clear(area);if(r.status!=='completed'){area.append(node('p',r.result.message||r.status,'error'));return}area.append(node('p',r.result.answer.explanation||r.result.answer.summary||'', 'usage-summary'));if(r.result.answer.script)code(area,'Script',r.result.answer.script);for(const [k,v] of Object.entries(r.result.commands||{}))code(area,k,v);if(r.result.answer.questions?.length)area.append(node('p',r.result.answer.questions.join('\n')))};await poll()}
action('#close-usage',async()=>$('#usage-dialog').close());
form('#suggestion-form',async()=>{if(!state.conversation){const c=await api('/api/advisor/conversations',{title:$('#suggestion-message').value.slice(0,100)});state.conversation=c.id;workspace.storage.setItem('biopack.studio.conversation',c.id)}await api(`/api/advisor/conversations/${state.conversation}/messages`,{message:$('#suggestion-message').value,request_id:uuid(),locale:state.locale,mode:'llm'});$('#suggestion-message').value='';await pollConversation()});
action('#new-conversation',async()=>{state.conversation=null;state.lastConversation=null;workspace.storage.removeItem('biopack.studio.conversation');clear($('#suggestion-results'))});
async function pollConversation(){if(!state.conversation)return;const c=await api('/api/advisor/conversations/'+state.conversation);state.lastConversation=c;renderConversation(c)}
function renderConversation(c){const area=clear($('#suggestion-results'));for(const turn of c.turns){const card=node('article',undefined,'card answer');card.append(node('p',turn.payload.message,'user-question'));const result=turn.result;card.append(node('p',result.summary||result.error||t(['queued','running'].includes(turn.status)?'working':turn.status),'answer-text'));if(result.model_status&&result.model_status!=='passed')card.append(node('p',t('localFallback'),'hint'));for(const m of result.recommendations||[]){const row=node('div',undefined,'recommendation');row.append(node('h3',m.method_name),node('p',m.reason||m.main_use));const actions=node('div',undefined,'actions');for(const installed of m.availability?.methods||[])actions.append(link(t('openImage')+' · '+installed.name,'#library/'+installed.method_id));if(!m.availability?.methods?.length){const b=node('button',t('packageMethod'),'secondary');b.addEventListener('click',async()=>{try{const h=await api(`/api/advisor/conversations/${c.id}/handoff/${m.method_id}`,{});await newProject();$('#package-goal').value=h.goal;workspace.storage.setItem('biopack.studio.goal.'+state.project,h.goal);for(const repo of h.repositories)await material({kind:'repository',title:m.method_name,...repo});location.hash='#packaging'}catch(e){fail(e)}});actions.append(b)}if(m.official_docs_url)actions.append(safeLink(t('docs'),m.official_docs_url));if(m.paper_url)actions.append(safeLink(t('paper'),m.paper_url));row.append(actions);card.append(row)}area.append(card)}}
function modelFields(){
  const p=$('#model-provider').value, cli=['codex','codex_desktop','workbuddy'].includes(p);
  for(const id of ['#model-url','#model-key']){
    $(id).disabled=cli;
    $(id).parentElement.hidden=cli;
  }
  const zh=state.locale==='zh-CN';
  $('#model-name').placeholder=p==='codex_desktop'?(zh?'留空使用默认模型':'Optional · use default model'):cli?(zh?'留空使用 CLI 默认模型':'Optional · use CLI default'):'';
  const saved=state.settings?.has_api_key && $('#model-url').value===state.settings.base_url;
  $('#key-status').textContent=p==='workbuddy'?(zh?
    '先在运行机器上用同一账号登录 codebuddy。实际请求会使用账号积分，检查 CLI 不消耗积分。':
    'Sign in to codebuddy on the run host with your WorkBuddy account. Model requests use credits. The CLI check is offline.'):
    p==='codex_desktop'?(workspace.selectedRemote()?(zh?
      '保存后，当前服务器可通过 SSH 将提示词和所需材料发到本机 Codex 桌面客户端内置引擎，使用本机账号额度。请保持本机服务在线，重连后再次保存。':
      'Saving lets this server send prompts and evidence over SSH to your local Codex Desktop engine using your account. Keep this service running and save again after reconnecting.'):
      (zh?'使用本机 Codex 桌面客户端内置引擎，无需另装 CLI。':'Uses the engine bundled with the local Codex desktop app.')):
    p==='codex'?(zh?'使用运行机器上已登录的 Codex CLI。':'Uses the Codex CLI login on the run host.'):
    t(saved?'keySaved':'keyMissing');
  $('#test-model').textContent=p==='codex_desktop'?(zh?'检测本机客户端':'Check local app'):cli?(zh?'检查 CLI':'Check CLI'):t('testConnection');
  $('#workbuddy-turn').hidden=p!=='workbuddy';
  $('#workbuddy-turn').textContent=zh?'试用一次（消耗积分）':'Test once (uses credits)';
}
async function loadSettings(){
  const s=await api('/api/model-settings');
  state.settings=s;
  $('#model-provider').value=['codex','codex_desktop','workbuddy'].includes(s.provider)?s.provider:
    ['openai','deepseek'].includes(s.preset)?s.preset:'custom';
  $('#model-url').value=s.base_url;
  $('#model-name').value=s.model;
  modelFields();
  const d=await api('/api/codex-desktop');
  const zh=state.locale==='zh-CN';
  $('#model-provider option[value="codex_desktop"]').textContent='Codex Desktop · '+(d.available?
    (zh?'本机已检测到':'Detected locally'):(zh?'本机不可用':'Unavailable locally'));
  if(s.provider==='codex_desktop' && workspace.selectedRemote()){
    $('#model-result').textContent=d.connected?(zh?'已连接本机客户端回传':'Desktop relay connected'):
      (zh?'回传未连接，请再次保存以启用。':'Relay disconnected. Save again to enable.');
  }
}
$('#model-provider').addEventListener('change',()=>{
  const p=$('#model-provider').value;
  $('#model-key').value='';
  $('#model-result').textContent='';
  const preset=state.settings?.presets.find(x=>x.id===p);
  $('#model-url').value=preset?.base_url||'';
  $('#model-name').value=p==='deepseek'?'deepseek-chat':'';
  modelFields();
});
$('#model-url').addEventListener('input',modelFields);
function modelPayload(){
  const p=$('#model-provider').value,s=state.settings||{},cli=['codex','codex_desktop','workbuddy'].includes(p);
  return {provider:cli?p:'openai_compatible',preset:cli?'custom':p,base_url:cli?'':$('#model-url').value,
    model:$('#model-name').value,response_mode:s.response_mode||'json_object',max_calls:s.max_calls??null,
    timeout_seconds:s.timeout_seconds??420,max_output_tokens:s.max_output_tokens??8192,
    token_limit_field:s.token_limit_field||'max_tokens',
    ...(!cli&&$('#model-key').value?{api_key:$('#model-key').value}:{})};
}
form('#settings-form',async()=>{
  await api('/api/model-settings',modelPayload(),'PUT');
  $('#model-key').value='';
  await loadSettings();
  if(state.settings.provider!=='codex_desktop'||!workspace.selectedRemote())$('#model-result').textContent=t('saved');
});
action('#workbuddy-turn',async()=>{
  if($('#model-provider').value!=='workbuddy')return;
  const zh=state.locale==='zh-CN', area=$('#model-result');
  const model=$('#model-name').value.trim();
  const controls=[$('#model-provider'),$('#model-name'),$('#test-model'),$('#settings-form button[data-t="save"]')];
  controls.forEach(e=>e.disabled=true);
  area.textContent=t('working');
  try{
    const r=await api('/api/model-settings/workbuddy-turn',{model,use_credits:true});
    const reported=r.response_model || (zh?'未返回模型 ID':'Model ID not reported');
    const amount=r.credits==null?(zh?'未返回用量':'Usage unavailable'):
      (zh?'本次 '+r.credits+' 积分':r.credits+' credits')+
      (r.credit_status==='partial'?(zh?'（部分记录）':' (partial)'):'');
    const message=r.status==='passed'&&!zh?'Request and JSON validation passed.':r.message;
    area.textContent=[message,reported,amount].join(' · ');
  }catch(err){area.textContent=err.message}
  finally{controls.forEach(e=>e.disabled=false)}
});
action('#test-model',async()=>{
  const area=$('#model-result');
  area.textContent=t('working');
  try{
    const r=await api('/api/model-settings/test',modelPayload());
    area.textContent=[r.response_model,r.message,r.elapsed_seconds==null?'':r.elapsed_seconds+' s'].filter(Boolean).join(' · ');
  }catch(err){area.textContent=err.message}
});
function conversionSpec(){const spec=JSON.parse($('#mapping-json').value||'{}');Object.assign(spec,{output_format:$('#output-format').value,output_object:$('#output-object').value,axis:$('#conversion-axis').value,layer:$('#conversion-layer').value,assay:$('#conversion-assay').value,id_column:$('#id-column').value,allow_omissions:$('#allow-omissions').checked});spec.semantics={...spec.semantics};for(const [field,selector] of [['modality','#conversion-modality'],['scale','#conversion-scale']]){if($(selector).value)spec.semantics[field]=$(selector).value;else delete spec.semantics[field]}return spec}
function fillMapping(spec){spec=structuredClone(spec);if(['rna','atac'].includes(spec.semantics?.modality?.toLowerCase()))spec.semantics.modality=spec.semantics.modality.toLowerCase();const map={output_format:'#output-format',output_object:'#output-object',axis:'#conversion-axis',layer:'#conversion-layer',assay:'#conversion-assay',id_column:'#id-column'};for(const[k,id]of Object.entries(map))if(spec[k]!==undefined)$(id).value=spec[k];if(spec.semantics?.modality)$('#conversion-modality').value=spec.semantics.modality;if(spec.semantics?.scale)$('#conversion-scale').value=spec.semantics.scale;$('#allow-omissions').checked=spec.allow_omissions===true;$('#mapping-json').value=JSON.stringify(Object.fromEntries(Object.entries(spec).filter(([k])=>!Object.keys(map).includes(k)&&k!=='allow_omissions')),null,2)}
$('#conversion-file').addEventListener('change',async()=>{const f=$('#conversion-file').files[0];if(!f)return;$('#inspection').textContent=t('uploading');$('#convert').disabled=true;$('#plan-conversion').disabled=true;state.inspection=null;state.sidecar=null;state.companion=null;state.lastInspection=null;state.lastConversion=null;fillMapping({axis:'unknown',layer:'X',assay:'',id_column:'',semantics:{}});$('#conversion-modality').value='';$('#conversion-scale').value='';$('#conversion-sidecar').value='';$('#conversion-companion').value='';clear($('#conversion-downloads'));$('#conversion-plan').textContent='';$('#recommend-converted').hidden=true;try{const fd=new FormData();fd.append('file',f);state.upload=await api('/api/uploads',fd);const r=await api('/api/conversions',{action:'inspect',request_id:uuid(),upload_id:state.upload.id});state.conversion=r.id;workspace.storage.setItem('biopack.studio.conversion',r.id);await pollConversion()}catch(e){fail(e)}});
async function restoreConversion(){const rows=await api('/api/conversions');const saved=workspace.storage.getItem('biopack.studio.conversion');const row=rows.find(r=>r.id===saved)||rows[0];if(row){state.conversion=row.id;workspace.storage.setItem('biopack.studio.conversion',row.id);await pollConversion()}else workspace.storage.removeItem('biopack.studio.conversion')}
for(const [id,key] of [['#conversion-sidecar','sidecar'],['#conversion-companion','companion']])$(id).addEventListener('change',async()=>{const f=$(id).files[0];state[key]=null;if(!f)return;try{const fd=new FormData();fd.append('file',f);state[key]=await api('/api/uploads',fd)}catch(e){fail(e)}});
async function pollConversion(){if(!state.conversion)return;const restoring=!state.lastConversion;const r=await api('/api/conversions/'+state.conversion);if(restoring){if(!$('#conversion-goal').value)$('#conversion-goal').value=r.payload.goal||'';if(r.payload.action!=='inspect')fillMapping(r.payload.spec)}state.lastConversion=r;syncBusy();if(r.payload.sidecar_upload_id)state.sidecar={id:r.payload.sidecar_upload_id};if(r.payload.companion_upload_id)state.companion={id:r.payload.companion_upload_id};if(!state.upload||state.upload.id!==r.payload.upload_id)state.upload=await api('/api/uploads/'+r.payload.upload_id);if(r.payload.inspection_id&&!state.inspection){const prior=await api('/api/conversions/'+r.payload.inspection_id);state.inspection=prior.id;state.lastInspection=prior.result.inspection;renderInspection(prior.result.inspection)}renderConversion(r);if(r.status==='passed'){if(r.payload.action==='inspect'){state.inspection=r.id;state.lastInspection=r.result.inspection;renderInspection(r.result.inspection);$('#conversion-axis').value=r.result.inspection.axis||'unknown';$('#conversion-layer').value=r.result.inspection.layers?.[0]||'X';if(r.result.inspection.columns)$('#id-column').value=r.result.inspection.columns[0]||'';$('#plan-conversion').disabled=false;$('#convert').disabled=false}else if(r.payload.action==='plan'){fillMapping(r.result.plan.mapping);$('#conversion-plan').textContent=r.result.plan.explanation+'\n'+(r.result.plan.questions||[]).join('\n');$('#convert').disabled=false;$('#plan-conversion').disabled=false}else{const files=await api('/api/conversions/'+r.id+'/files');const area=clear($('#conversion-downloads'));const list=node('div',undefined,'download-list');for(const f of files){const a=link(f.name,'/api/conversions/'+r.id+'/download/'+f.name.split('/').map(encodeURIComponent).join('/'));a.download=f.name.split('/').pop();a.append(node('small',size(f.bytes)));list.append(a)}area.append(list);$('#recommend-converted').hidden=false;$('#convert').disabled=false;$('#plan-conversion').disabled=!state.inspection}}else if(['failed','cancelled','interrupted'].includes(r.status)){$('#convert').disabled=!state.upload;$('#plan-conversion').disabled=!state.inspection}}
function renderInspection(v){const area=clear($('#inspection'));area.className='file-structure';info(area,'Format',v.format+' · '+v.object_class);if(v.shape)info(area,t('shape'),v.shape.join(' × '));if(v.layers?.length)info(area,t('matrixLayer'),v.layers.join(', '));const columns=v.columns||v.obs_columns;if(columns?.length){area.append(node('strong',t('columns')),node('p',columns.slice(0,40).join(', ')+(columns.length>40?' …':'')))}if(v.omitted_components?.length)info(area,t('omissions'),v.omitted_components.join(', '));const components=v.additional_components;if(components){const extra=[...(components.uns_keys||[]).filter(k=>!['biopack','biopack_conversion'].includes(k)).map(k=>'uns/'+k),...(components.obsp||[]).map(k=>'obsp/'+k),...(components.raw?['raw']:[])];if(extra.length)info(area,t('omissions'),extra.join(', '))}if(v.semantics?.modality)$('#conversion-modality').value=v.semantics.modality;if(v.semantics?.scale)$('#conversion-scale').value=v.semantics.scale}
function renderConversion(r){
  $('#recommend-converted').hidden=!(r.status==='passed'&&r.result.conversion);
  const area=clear($('#conversion-status'));
  area.append(node('p',t(r.status==='passed'?'ready':r.status),'status-line'));
  if(r.result.message)area.append(node('p',r.result.message,'error'));
  if(['unconfirmed','label_mismatch'].includes(r.result.cleanup?.status)){
    const warning=state.locale==='zh-CN'?'未能确认临时容器已清理，请检查当前运行机器的 Docker。':'Temporary container cleanup was not confirmed. Check Docker on the selected machine.';
    area.append(node('p',warning,'error'));
  }
  if(r.result.elapsed_seconds!==undefined)info(area,'Time',r.result.elapsed_seconds.toFixed(1)+' s');
  if(r.result.conversion){
    info(area,t('shape'),r.result.conversion.shape.join(' × '));
    info(area,t('outputFormat'),r.result.conversion.output_format);
    if(r.result.conversion.omitted_components?.length)info(area,t('omissions'),r.result.conversion.omitted_components.join(', '));
  }
  $('#cancel-conversion').hidden=!['queued','running'].includes(r.status);
}
async function submitConversion(actionName){if(['queued','running'].includes(state.lastConversion?.status))return;if(!state.upload)throw Error(t('selectData'));const row=await api('/api/conversions',{action:actionName,request_id:uuid(),upload_id:state.upload.id,inspection_id:state.inspection,goal:$('#conversion-goal').value,locale:state.locale,sidecar_upload_id:state.sidecar?.id||null,companion_upload_id:state.companion?.id||null,spec:conversionSpec()});state.conversion=row.id;workspace.storage.setItem('biopack.studio.conversion',row.id);clear($('#conversion-downloads'));$('#convert').disabled=true;await pollConversion();syncBusy()}
action('#plan-conversion',()=>submitConversion('plan'));action('#convert',()=>submitConversion('convert'));action('#cancel-conversion',async()=>{if(confirm(t('confirmCancel')))await api('/api/conversions/'+state.conversion+'/cancel',{});await pollConversion()});action('#recommend-converted',async()=>{const c=state.lastConversion.result.conversion;$('#suggestion-message').value=(state.locale==='en'?'Recommend methods for this data: ':'请为这些数据推荐方法：')+JSON.stringify({format:c.output_format,shape:c.shape,semantics:c.semantics,goal:$('#conversion-goal').value});location.hash='#suggestions';$('#suggestion-message').focus()});
setInterval(async()=>{if(!state.connected||state.polling)return;state.polling=true;try{if(state.lastJob&&['queued','running','preparing','cancelling'].includes(state.lastJob.status))await pollPackage();if(state.lastConversation?.turns?.some(x=>['queued','running'].includes(x.status)))await pollConversation();if(state.lastConversion&&['queued','running'].includes(state.lastConversion.status))await pollConversion()}catch(e){console.warn(e.message)}finally{state.polling=false}},4000);
workspace.install();
imageMarket.install();
buildHistory.install();
(async()=>{setLanguage();const params=new URLSearchParams(location.hash.slice(1));const token=params.get('token');if(token)history.replaceState(null,'',location.pathname+'#packaging');try{await connect(token)}catch(e){state.connected=false;$('#connection').hidden=workspace.initialized();route();$('#connection-state').textContent=t('disconnected');notice(e.message)}})();

async function loadComponent(){const list=clear($("#component-downloads"));list.className="download-list";for(const f of await api("/api/conversion-component")){const a=link(f.name,"/api/conversion-component/download/"+f.name.split("/").map(encodeURIComponent).join("/"));a.download=f.name;a.append(node("small",size(f.bytes)));list.append(a)}}

async function loadConversionInputs(){const picker=clear($('#conversion-existing'));const first=node('option',t('chooseUploaded'));first.value='';picker.append(first);for(const row of await api('/api/conversion-inputs')){const option=node('option',row.name+' · '+size(row.size));option.value=row.id;picker.append(option)}}
action('#use-uploaded',async()=>{const id=$('#conversion-existing').value;if(!id)throw Error(t('chooseUploaded'));state.upload=await api('/api/uploads/'+id);state.inspection=null;state.sidecar=null;state.companion=null;state.lastConversion=null;state.lastInspection=null;fillMapping({axis:'unknown',layer:'X',assay:'',id_column:'',semantics:{}});$('#conversion-modality').value='';$('#conversion-scale').value='';clear($('#conversion-downloads'));$('#conversion-plan').textContent='';$('#recommend-converted').hidden=true;const row=await api('/api/conversions',{action:'inspect',request_id:uuid(),upload_id:id});state.conversion=row.id;workspace.storage.setItem('biopack.studio.conversion',row.id);await pollConversion()});

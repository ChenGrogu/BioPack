'use strict';
const $=s=>document.querySelector(s), esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const t=x=>BioPackI18n.t(x), mark=x=>BioPackI18n.markup(x);
let bundles=[],methods=[],draft=null;
function indexStatus(index){$('#index-status').textContent=`${index.method_count} ${t('个方法')} · ${index.dependency_method_count} ${t('项有版本化依赖依据')} · ${index.engine} · ${index.catalogue_as_of}`;}
$('#knowledge-refresh').onclick=async()=>{const b=$('#knowledge-refresh');b.disabled=true;try{indexStatus((await api('/knowledge/refresh',{method:'POST'})).index);}catch(e){error(e);}finally{b.disabled=false;}};
try{draft=JSON.parse(sessionStorage.getItem('biopack.benchmarkDraft')||'null');}catch{}
async function api(path,options={}){const headers={...(options.headers||{})};const token=sessionStorage.getItem('biopack-token');if(token)headers.Authorization='Bearer '+token;if(options.body&&!(options.body instanceof FormData)){headers['Content-Type']='application/json';options.body=JSON.stringify(options.body);}const r=await fetch('/api'+path,{...options,headers});if(r.status===401)$('#prep-login').hidden=false;const data=await r.json();if(!r.ok)throw new Error(typeof data.detail==='string'?data.detail:JSON.stringify(data));return data;}
function error(e){$('#prep-error').textContent=e.message||String(e);$('#prep-error').hidden=false;}
function page(){const name=location.hash==='#benchmark'?'benchmark':'knowledge';for(const n of ['knowledge','benchmark']){$('#'+n+'-page').hidden=n!==name;document.querySelector(`[data-page="${n}"]`).setAttribute('aria-current',n===name?'page':'false');}}
function safeURL(raw){try{const u=new URL(raw);return ['https:','http:'].includes(u.protocol)?u.href:null;}catch{return null;}}
function link(url,label){const u=safeURL(url);return u?`<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(t(label))}</a>`:'';}
function renderMethods(rows){methods=rows;$('#knowledge-results').innerHTML=rows.map((m,i)=>`<article class="prep-method"><div><h3>${esc(m.method_name)}</h3><div class="prep-meta">${esc(m.platform||'—')}<br>${esc(m.domains.join(' / '))}<br>${esc(t('目录版本'))}: ${esc(m.latest_version||t('未确认'))}<br>${esc(m.software_checked_on||'')}</div></div><div><p>${esc(m.main_use)}</p><p class="prep-meta">${esc(t('输入'))}: ${esc(m.input_data||'—')}<br>${esc(t('输出'))}: ${esc(m.output_data||'—')}</p>${link(m.code_url,'官方仓库')}${link(m.official_docs_url,'官方文档')}${link(m.paper_url,'论文')}<details><summary>${esc(t('依赖与版本依据'))} · ${m.dependencies.length||esc(t('尚未采集'))}</summary><pre>${esc(m.dependencies.length?JSON.stringify(m.dependencies,null,2):t('索引暂无固定版本的依赖声明。封装时仍会读取该版本的安装文件；不会据此推断无依赖。'))}</pre></details><button class="secondary" data-package-reference="${i}">${esc(t('作为封装参考'))}</button></div></article>`).join('')||`<p>${esc(t('没有匹配的候选方法'))}</p>`;document.querySelectorAll('[data-package-reference]').forEach(b=>b.onclick=()=>{const m=methods[Number(b.dataset.packageReference)];sessionStorage.setItem('biopack.packageReference',JSON.stringify({name:m.method_name,code_url:m.code_url,query:$('#knowledge-query').value,index:m.index_fingerprint}));location.href='/#new';});}
$('#knowledge-form').onsubmit=async e=>{e.preventDefault();$('#prep-error').hidden=true;const button=e.submitter;button.disabled=true;try{const d=$('#knowledge-domain').value,r=await api('/knowledge/search',{method:'POST',body:{query:$('#knowledge-query').value,domains:d?[d]:[],limit:15}});renderMethods(r.results);}catch(e){error(e);}finally{button.disabled=false;}};
function selectedEntries(){
 return [...document.querySelectorAll('#benchmark-methods input:checked')].map(x=>x.value);
}
function updateBundleChoices(){
 const inputs=[...document.querySelectorAll('#benchmark-methods input')];
 const first=inputs.find(x=>x.checked);
 for(const input of inputs){
  const mismatch=first&&first.dataset.digest!==input.dataset.digest;
  input.disabled=!input.dataset.digest||!!mismatch;
  input.closest('label').querySelector('.comparison-reason').textContent=!input.dataset.digest
   ?t('此交付包的规范无法核实或与当前校验规则不符。')
   :mismatch?t('与已选规范不同。取消当前选择后可切换。'):'';
 }
}
function renderBundles(selection){
 const cid=$('#benchmark-contract').value;
 const rows=bundles.filter(b=>b.contract_id===cid);
 const selected=selection instanceof Set?selection:new Set([draft?.entry_id]);
 const choices=rows.map(b=>{
  const hash=b.frozen_definition_sha256;
  const ready=b.benchmark_compatible&&/^[0-9a-f]{64}$/.test(hash||'');
  return `<label class="prep-selection"><input type="checkbox" value="${esc(b.entry_id)}" data-digest="${ready?hash:''}" ${ready&&selected.has(b.entry_id)?'checked':''}><span>${esc(b.organization?.title||b.default_title)} · ${esc(b.version)}<small>${esc(b.tool_id)} · ${esc(b.image_id.slice(0,22))}${b.has_sif?' · Docker / SIF':' · Docker'}</small><small title="${esc(hash)}">${esc(t('规范摘要'))} · ${hash?esc(hash.slice(0,16))+'…':'—'}</small><small class="comparison-reason"></small></span></label>`;
 });
 const mixed=new Set(rows.map(b=>b.frozen_definition_sha256).filter(Boolean)).size>1;
 $('#benchmark-methods').innerHTML=(mixed?`<p class="muted">${esc(t('相同接口编号下有不同的输入输出规范。请勾选规范摘要相同的方法。'))}</p>`:'')+choices.join('');
 updateBundleChoices();
}
$('#benchmark-methods').onchange=updateBundleChoices;
async function upload(file){const body=new FormData();body.append('file',file);return (await api('/uploads',{method:'POST',body})).id;}
function receipt(r){const status=r.status==='passed'?t('输入预检通过，分析尚未执行'):r.status;$('#benchmark-result').innerHTML=`<section class="prep-receipt ${r.status==='failed'?'failed':''}"><h3>${esc(status)}</h3><dl><dt>${esc(t('名称'))}</dt><dd>${esc(r.title)}</dd><dt>${esc(t('标准接口'))}</dt><dd>${esc(r.contract_id||'—')}</dd><dt>${esc(t('准备编号'))}</dt><dd>${esc(r.id)}</dd></dl>${r.error?`<p>${esc(r.error.code)}: ${esc(r.error.message)}</p>`:''}${r.rows?.length?`<table><thead><tr><th>${esc(t('方法'))}</th><th>${esc(t('请求'))}</th><th>${esc(t('输入检查'))}</th></tr></thead><tbody>${r.rows.map(x=>`<tr><td>${esc(r.methods?.find(m=>m.entry_id===x.entry_id)?.tool_id||x.entry_id.slice(0,12))}</td><td>${esc(x.request)}<br><span class="muted">SHA256 ${esc(x.request_sha256.slice(0,16))}…</span></td><td>${esc(x.input_check)}</td></tr>`).join('')}</tbody></table>`:''}${r.status==='passed'?`<p><a href="/api/benchmarks/${esc(r.id)}/export">${esc(t('下载准备包'))} ↓</a></p><p class="muted">${esc(t('包含同一请求与数据、接口定义和独立运行器。镜像单独获取；不包含新的分析结果。'))}</p>`:''}</section>`;}
async function history(){const rows=await api('/benchmarks');$('#benchmark-history').innerHTML=rows.map(r=>`<div class="prep-history-row"><div><strong>${esc(r.title||r.id.slice(0,8))}</strong><p>${esc(r.status)} · ${esc(r.id.slice(0,12))}</p></div><button class="secondary" data-preparation="${esc(r.id)}">${esc(t('查看记录'))}</button></div>`).join('')||`<p class="muted">${esc(t('还没有准备记录'))}</p>`;document.querySelectorAll('[data-preparation]').forEach(b=>b.onclick=async()=>{try{receipt(await api('/benchmarks/'+b.dataset.preparation));}catch(e){error(e);}});}
async function submitPreparation(body){$('#benchmark-submit').disabled=true;$('#prep-error').hidden=true;sessionStorage.setItem('biopack.benchmarkPending',JSON.stringify(body));$('#benchmark-retry').hidden=false;try{const r=await api('/benchmarks',{method:'POST',body});receipt(r);sessionStorage.removeItem('biopack.benchmarkPending');$('#benchmark-retry').hidden=true;await history();}catch(e){error(e);await history().catch(()=>{});}finally{$('#benchmark-submit').disabled=false;}}
$('#benchmark-form').onsubmit=async e=>{e.preventDefault();try{const entries=selectedEntries();if(entries.length<2)throw new Error(t('请选择至少两个方法版本'));
 const picked=entries.map(id=>bundles.find(b=>b.entry_id===id));
 if(picked.some(b=>!b?.benchmark_compatible||!b.frozen_definition_sha256||b.contract_id!==$('#benchmark-contract').value||b.frozen_definition_sha256!==picked[0].frozen_definition_sha256))throw new Error(t('相同接口编号下有不同的输入输出规范。请勾选规范摘要相同的方法。'));
 const reqFiles=[...$('#benchmark-requests').files],dataFiles=[...$('#benchmark-data').files];if(!reqFiles.length&&!draft?.request_id)throw new Error(t('请上传标准请求，或从数据转换页面带入'));const request_ids=reqFiles.length?await Promise.all(reqFiles.map(upload)):[draft.request_id];const data_ids=reqFiles.length?await Promise.all(dataFiles.map(upload)):draft.data_ids;await submitPreparation({request_id:crypto.randomUUID(),title:$('#benchmark-title').value,entry_ids:entries,request_ids,data_ids});}catch(e){error(e);}};
$('#benchmark-retry').onclick=()=>{const raw=sessionStorage.getItem('biopack.benchmarkPending');if(raw)submitPreparation(JSON.parse(raw));};
$('#benchmark-contract').onchange=renderBundles;window.addEventListener('hashchange',page);window.addEventListener('biopack:locale',()=>{if(methods.length)renderMethods(methods);renderBundles(new Set(selectedEntries()));});
(async()=>{page();$('#benchmark-retry').hidden=!sessionStorage.getItem('biopack.benchmarkPending');try{if(sessionStorage.getItem('biopack-token'))await api('/session',{method:'POST'});const [index,list]=await Promise.all([api('/knowledge/index'),api('/bundles')]);$('#index-status').textContent=`${index.method_count} ${t('个方法')} · ${index.dependency_method_count} ${t('项有版本化依赖依据')} · ${index.engine} · ${index.catalogue_as_of}`;bundles=list;const contracts=[...new Set(list.map(x=>x.contract_id))];$('#benchmark-contract').innerHTML=contracts.map(x=>`<option>${esc(x)}</option>`).join('');if(draft){const match=bundles.find(x=>x.entry_id===draft.entry_id);if(match)$('#benchmark-contract').value=match.contract_id;$('#benchmark-reused').textContent=t('已带入数据转换生成的请求和输入。重新上传请求后将改用本次上传文件。');}renderBundles();await history();}catch(e){error(e);}})();

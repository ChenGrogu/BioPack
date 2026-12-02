/* Persistent method-set planning. No packaging is started by rendering or polling. */
(()=>{
 let current=null,pending=null,busy=false;
 const saved='biopack.methodSetDraft',active='biopack.methodSetActive',retry='biopack.methodSetPending';
 const fields=['study-title','study-methods','study-goal','study-input','study-output','study-contract','study-custom'];
 const label=s=>esc(t(s));
 function save(){sessionStorage.setItem(saved,JSON.stringify(Object.fromEntries(fields.map(id=>[id,$('#'+id).value]).concat([['study-share',$('#study-share').checked]]))));}
 function render(s){
  current=s;sessionStorage.setItem(active,s.id);
  const received=new Set((s.deliveries||[]).flatMap(d=>d.method_ids));
  $('#study-result').innerHTML=`<section class="prep-receipt"><h3>${esc(s.title)}</h3><p>${label('状态')}: ${esc(s.status)} · <code>${esc(s.id)}</code></p>
   <div class="study-method-list">${s.methods.map(m=>`<article><strong>${esc(m.name)}</strong><p>${m.repository?link(m.repository,'官方仓库'):label('需要补充源码地址')} · ${esc(m.revision)}</p><p class="muted">${label('依赖依据')}: ${m.dependencies.length} · ${received.has(m.method_id)?label('已有通过接口检查的交付'):label('尚无通过接口检查的交付')}</p></article>`).join('')}</div>
   ${s.interface?`<p><strong>${label('共同输入输出接口')}</strong><br><code>${esc(s.interface.contract_id)}</code></p><details><summary>${label('查看固定的输入输出规范')}</summary><pre>${esc(JSON.stringify(s.interface.definition,null,2))}</pre></details>`:`<p>${label('正在匹配共同接口，必要时提出自定义规范供确认。')}</p>`}
   ${s.proposal?.reason?`<p>${esc(s.proposal.reason)}</p>`:''}${s.error?`<p role="alert">${esc(JSON.stringify(s.error))}</p>`:''}
   ${(s.proposal?.missing_information||[]).map(x=>`<p>${esc(x)}</p>`).join('')}
   <p class="muted">${label('向量检索提供源码和依赖线索。镜像分组以实际版本、依赖检查和执行结果为准；合并失败会尝试独立环境。')}</p>
   ${s.plan_job?`<p><a href="/#jobs" data-job-link="${esc(s.plan_job)}">${label('接口规划任务')}: ${esc(s.plan_job.slice(0,12))} · ${esc(s.plan_job_status)}</a></p>`:''}
   ${(s.jobs||[]).map(j=>`<p><a href="/#jobs" data-job-link="${esc(j.id)}">${label('构建任务')}: ${esc(j.id.slice(0,12))}</a> · ${esc(j.status)}</p>`).join('')}
   ${s.deliveries?.length?`<h4>${label('镜像组合与方法')}</h4>${(s.images||[]).map(img=>`<div class="study-image"><code>${esc(img.image_id)}</code><ul>${s.deliveries.filter(d=>d.image_id===img.image_id).map(d=>`<li>${esc(d.tool_id)}</li>`).join('')}</ul></div>`).join('')}`:''}
   <div class="study-actions">${s.status==='ready'&&!s.build_jobs.length?`<button id="study-build">${label('确认接口并开始创建镜像')}</button>`:''}
   ${['planning','building'].includes(s.status)?`<button id="study-cancel" class="secondary">${label('取消当前任务')}</button>`:''}
   ${s.status!=='building'&&s.deliveries?.length?`<a class="study-export" href="/api/benchmark-studies/${esc(s.id)}/export">${label('导出镜像组合与使用说明')} ↓</a>`:''}
   <button class="secondary" id="study-reload">${label('刷新状态')}</button></div></section>`;
  $('#study-build')?.addEventListener('click',()=>action('build'));$('#study-cancel')?.addEventListener('click',()=>action('cancel'));
  $('#study-reload').onclick=refresh;
  document.querySelectorAll('[data-job-link]').forEach(a=>a.href='/#view=jobs&job='+encodeURIComponent(a.dataset.jobLink));
 }
 async function action(name){if(busy)return;busy=true;const b=$('#study-'+name);if(b)b.disabled=true;try{render(await api('/benchmark-studies/'+current.id+'/'+name,{method:'POST'}));await historyStudies();}catch(e){error(e);}finally{busy=false;if(b)b.disabled=false;}}
 async function refresh(){if(!current||busy)return;try{render(await api('/benchmark-studies/'+current.id));}catch(e){error(e);}}
 async function historyStudies(){const rows=await api('/benchmark-studies');$('#study-history').innerHTML=rows.map(s=>`<div class="prep-history-row"><div><strong>${esc(s.title)}</strong><p>${s.methods.length} ${label('个方法')} · ${esc(s.status)}</p></div><button class="secondary" data-study="${esc(s.id)}">${label('查看记录')}</button></div>`).join('')||`<p class="muted">${label('还没有方法集记录')}</p>`;document.querySelectorAll('[data-study]').forEach(b=>b.onclick=async()=>{try{render(await api('/benchmark-studies/'+b.dataset.study));}catch(e){error(e);}});}
 async function files(id){return Promise.all([...$('#'+id).files].map(upload));}
 async function submit(body){pending=body;sessionStorage.setItem(retry,JSON.stringify(body));$('#study-retry').hidden=false;render(await api('/benchmark-studies',{method:'POST',body}));sessionStorage.removeItem(retry);pending=null;$('#study-retry').hidden=true;await historyStudies();}
 $('#study-form').onsubmit=async e=>{e.preventDefault();if(busy)return;busy=true;$('#study-submit').disabled=true;$('#prep-error').hidden=true;try{
  save();const interfaces=$('#study-custom').value.trim()?JSON.parse($('#study-custom').value):{version:'1.0.0',mode:'auto',contracts:[]};
  const request_ids=await files('study-requests'),data_ids=await files('study-data');
  await submit({request_id:crypto.randomUUID(),title:$('#study-title').value,methods:$('#study-methods').value,goal:$('#study-goal').value,
   input_description:$('#study-input').value,output_description:$('#study-output').value,contract_id:$('#study-contract').value||null,interfaces,
   reference_ids:await files('study-reference'),pdf_ids:await files('study-pdfs'),request_ids:request_ids.length?request_ids:(draft?.request_id?[draft.request_id]:[]),
   data_ids:request_ids.length?data_ids:(draft?.data_ids||data_ids),share_images:$('#study-share').checked});
 }catch(e){error(e);}finally{busy=false;$('#study-submit').disabled=false;}};
 $('#study-retry').onclick=async()=>{if(busy)return;busy=true;try{await submit(JSON.parse(sessionStorage.getItem(retry)));}catch(e){error(e);}finally{busy=false;}};
 for(const id of fields)$('#'+id).addEventListener('input',save);$('#study-share').addEventListener('change',save);
 window.addEventListener('biopack:locale',()=>{if(current)render(current);historyStudies().catch(()=>{});});
 setInterval(()=>{if(current&&['planning','building'].includes(current.status)&&!document.hidden)refresh();},5000);
 (async()=>{try{
  if(sessionStorage.getItem('biopack-token'))await api('/session',{method:'POST'});
  const specs=await api('/catalog');$('#study-contract').innerHTML=`<option value="" data-i18n="根据我的要求匹配或提出规范">${label('根据我的要求匹配或提出规范')}</option>`+specs.filter(s=>s.executable_checks).map(s=>`<option value="${esc(s.contract_id)}">${esc(s.contract_id)} · ${esc(s.lifecycle)}</option>`).join('');
  const previous=JSON.parse(sessionStorage.getItem(saved)||'null');if(previous){for(const id of fields)if(id in previous)$('#'+id).value=previous[id];$('#study-share').checked=previous['study-share']!==false;}
  $('#study-retry').hidden=!sessionStorage.getItem(retry);await historyStudies();const id=sessionStorage.getItem(active);if(id)render(await api('/benchmark-studies/'+id));
 }catch(e){error(e);}})();
})();

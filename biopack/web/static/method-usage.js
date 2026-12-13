'use strict';
(()=>{
 const tr=(zh,en)=>BioPackI18n.locale==='en'?en:zh;
 const dialog=document.createElement('dialog');dialog.id='method-usage-dialog';dialog.className='method-usage-dialog';document.body.append(dialog);
 let selected=null,last=null,timer=null;
 const savedKey=()=>`biopack.methodUsage.${selected.method_id}`;
 function frame(){
  const text=dialog.querySelector('textarea')?.value||'',entry=dialog.querySelector('select')?.value;
  dialog.innerHTML=`<button class="dialog-close icon-button" type="button" aria-label="${tr('关闭','Close')}">×</button><h2>${tr('查询方法用法','Ask about this method')}</h2><p>${esc(titleOf(selected))}</p><p class="hint">${tr('按镜像中的软件版本检索文档，生成脚本与离线运行命令。不会自动运行分析。','Search documentation for the software in this image and prepare scripts and offline commands. Analysis is not started automatically.')}</p><form id="method-usage-form"><label for="method-usage-image">${tr('使用哪个镜像','Select an image')}</label><select id="method-usage-image">${selected.capabilities.map(c=>`<option value="${c.entry_id}">${esc(c.version)} · ${esc(c.image_id.slice(0,24))} · ${esc(c.tool_id)}</option>`).join('')}</select><label for="method-usage-question">${tr('想做什么分析？描述已有数据和需要的结果','What would you like to do? Describe your data and desired output')}</label><textarea id="method-usage-question" rows="5" required minlength="3" placeholder="${tr('例如：我有 scRNA 原始 counts 的 h5ad，X 是整数计数。用当前镜像计算逐细胞 QC，导出 TSV，不做过滤。','For example: my scRNA h5ad contains raw integer counts in X. Calculate per-cell QC and export TSV without filtering.')}" maxlength="16000"></textarea><button class="primary" type="submit">${tr('检索文档并生成用法','Find documentation & prepare commands')}</button></form><p id="method-usage-status" role="status"></p><div id="method-usage-answer"></div>`;
  dialog.querySelector('textarea').value=text;if(entry)dialog.querySelector('select').value=entry;
  dialog.querySelector('.dialog-close').onclick=()=>dialog.close();
  dialog.querySelector('form').onsubmit=async event=>{
   event.preventDefault();const button=event.submitter;button.disabled=true;
   try{
    const record=await api(`/methods/${selected.method_id}/usage-questions`,{method:'POST',body:{request_id:crypto.randomUUID().replaceAll('-',''),entry_id:dialog.querySelector('select').value,question:dialog.querySelector('textarea').value,locale:BioPackI18n.locale}});
    localStorage.setItem(savedKey(),record.id);last=record;render();poll(record.id);
   }catch(e){dialog.querySelector('#method-usage-status').textContent=e.message;button.disabled=false;}
  };
  if(last)render();
 }
 function render(){
  if(!last)return;const r=last.result||{},busy=['queued','running'].includes(last.status);
  dialog.querySelector('button[type=submit]').disabled=busy;
  const stage={reading_installed_documentation:tr('正在读取镜像中的软件文档','Reading documentation from the image'),preparing_usage:tr('正在生成当前版本的使用命令','Preparing commands for this version')};
  dialog.querySelector('#method-usage-status').textContent=busy?(stage[r.phase]||tr('正在等待处理','Queued')):last.status==='completed'?tr('用法已准备；分析尚未执行','Usage prepared; analysis has not been executed'):r.message||tr('请求已中断，可以重新提交','Request interrupted; submit a new question to continue');
  const target=dialog.querySelector('#method-usage-answer');target.replaceChildren();
  if(!r.answer)return;
  const a=r.answer;
  const title=document.createElement('h3');title.textContent=a.title;target.append(title);
  const p=document.createElement('p');p.textContent=a.explanation;target.append(p);
  if(a.requirements.length){const ul=document.createElement('ul');for(const x of a.requirements){const li=document.createElement('li');li.textContent=x;ul.append(li)}target.append(ul)}
  const versions=document.createElement('p');versions.className='hint';versions.textContent=Object.values(r.packages).flatMap(x=>Object.entries(x).map(([k,v])=>k+' '+v)).join(' · ');target.append(versions);
  if(r.commands){
   const entries=[...(r.commands.script_name?[[r.commands.script_name,r.commands.script]]:[]),['Docker',r.commands.docker],['SingularityCE',r.commands.singularity],['Slurm',r.commands.slurm]].filter(x=>x[1]);
   for(const [label,code] of entries){
    const section=document.createElement('details');if(label===r.commands.script_name||label==='Docker')section.open=true;
    const summary=document.createElement('summary');summary.textContent=label;section.append(summary);
    const pre=document.createElement('pre');pre.textContent=code;section.append(pre);
    const download=document.createElement('button');download.className='secondary';download.textContent=tr('下载','Download');download.onclick=()=>downloadText(label===r.commands.script_name?label:label.toLowerCase()+'.sh',code);section.append(download);
    target.append(section);
   }
   const note=document.createElement('p');note.className='hint';note.textContent=tr('先修改命令中的数据、脚本和输出路径及资源配置。原生用法的输入输出与标准示例分别验证；Slurm 模板需要配置集群分区和账号。','Set the data, script and output paths and resource values before running. Native usage is validated separately from the standard example. Set the cluster partition/account for Slurm.');target.append(note);
  }
  const evidence=document.createElement('details'),summary=document.createElement('summary');summary.textContent=tr('版本与文档依据','Version and documentation');evidence.append(summary);
  for(const item of r.documentation){const p=document.createElement('p');p.textContent=`${item.package} ${item.version} · ${item.entrypoint} · ${item.location}`;evidence.append(p)}
  const digest=document.createElement('p');digest.className='mono';digest.textContent=r.image_id;evidence.append(digest);target.append(evidence);
  const save=document.createElement('button');save.className='secondary';save.textContent=tr('保存完整用法记录','Save usage record');save.onclick=()=>downloadText('method-usage.json',JSON.stringify(last,null,2),'application/json');target.append(save);
 }
 async function poll(id){
  clearTimeout(timer);
  try{const record=await api('/method-usage/'+id);if(!selected||localStorage.getItem(savedKey())!==id)return;last=record;if(!dialog.querySelector('textarea').value)dialog.querySelector('textarea').value=record.payload.question;dialog.querySelector('select').value=record.payload.entry_id;render();if(['queued','running'].includes(record.status))timer=setTimeout(()=>poll(id),1500)}catch(e){dialog.querySelector('#method-usage-status').textContent=e.message;}
 }
 document.addEventListener('click',async event=>{
  const button=event.target.closest('[data-method-ask]');if(!button)return;
  if(selected?.method_id!==button.dataset.methodAsk)dialog.replaceChildren();
  selected=methodRows.find(m=>m.method_id===button.dataset.methodAsk);last=null;frame();dialog.showModal();
  const id=localStorage.getItem(savedKey());if(id)poll(id);
 });
 window.addEventListener('biopack:locale',()=>{if(selected&&dialog.open)frame()});
})();

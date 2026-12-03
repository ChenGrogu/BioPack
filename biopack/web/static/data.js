'use strict';
let preparedUploads=[],preparationResult=null,preparedRequest=null;
const semanticsDefaults={rna_cell:{modality:'rna',scale:'raw_counts',observation_unit:'cell',unit:'molecule',normalization:'none'},rna_spatial:{modality:'rna',scale:'raw_counts',observation_unit:'spatial_location',unit:'molecule',normalization:'none'},rna_bulk:{modality:'rna',scale:'raw_counts',observation_unit:'biological_sample',unit:'read',normalization:'none'},atac_cell:{modality:'atac',scale:'raw_counts',observation_unit:'cell',unit:'fragment',normalization:'none'}};
function setDataBusy(busy){
 $('#prepare-files').disabled=busy;
 $('#prepare-data').disabled=busy||!preparedUploads.length;
 $$('[data-remove-dataset]').forEach(button=>button.disabled=busy);
}
$('#prepare-files').onchange=async()=>{
 const input=$('#prepare-files'),files=Array.from(input.files),pending=[];
 if(!files.length)return;
 setDataBusy(true);
 $('#data-error').textContent='';
 let current='';
 try{
  if(preparedUploads.length+files.length>8)throw new Error(BioPackI18n.t("一次最多准备 8 份矩阵"));
  for(const file of files){
   current=file.name;
   const uploadRecord=await upload(file);
   const report=await api('/data/inspect/'+uploadRecord.id);
   if(!report.supported)throw new Error(report.reason);
   pending.push({upload:uploadRecord,report});
  }
  // Commit only a fully inspected batch. Prior cards remain editable while the request is pending.
  captureDataInputs();
  preparedUploads.push(...pending);
  renderDataInputs();
 }catch(e){
  $('#data-error').textContent=[current,e.message,BioPackI18n.t("本批文件未添加。请修正后重新选择。")].filter(Boolean).join(' · ');
 }finally{
  input.value='';
  setDataBusy(false);
 }
};
function renderDataInputs(){
 const text=zh=>`<span data-i18n="${esc(zh)}">${esc(BioPackI18n.t(zh))}</span>`;
 const option=(value,zh)=>`<option value="${value}" data-i18n="${esc(zh)}">${esc(BioPackI18n.t(zh))}</option>`;
 $('#data-datasets').innerHTML=preparedUploads.map((d,i)=>`<section class="data-dataset" data-dataset-index="${i}">
 <h3>${esc(d.upload.name)} <button class="icon-button" type="button" data-remove-dataset="${i}">${text('移除')}</button></h3>
 <p class="hint">${d.report.shape.join(' × ')} · ${esc(d.report.format)} · obs: ${esc(d.report.obs_columns.join(', ')||'—')} · obsm: ${esc(d.report.obsm.join(', ')||'—')}</p>
 <div class="organize-grid"><label>${text('使用的矩阵层')}<select class="data-layer">${d.report.layers.map(l=>`<option value="${esc(l.name)}">${esc(l.name)} · ${l.sparse?'Sparse':'Dense'}</option>`).join('')}</select></label>
 <label>${text('矩阵方向')}<select class="data-axis" ${d.report.format==='h5ad'?'disabled':''}>${option('observations_by_features','对象 × 特征')}${option('features_by_observations','特征 × 对象')}</select></label>
 <label>${text('数据语义预设（需有来源依据）')}<select class="data-kind">${option('','保留已有声明 / 手动填写')}${option('rna_cell','实测 scRNA 原始 UMI counts')}${option('rna_spatial','实测空间 RNA 原始 UMI counts')}${option('rna_bulk','实测 bulk RNA 原始 read counts')}${option('atac_cell','scATAC 原始 fragment counts')}</select></label>
 <label>${text('样本 ID（已有则留空）')}<input class="data-sample"></label>
 <label>${text('观测信息表（可选）')}<input class="data-obs" type="file" accept=".tsv,.csv"></label>
 <label>${text('特征信息表（可选）')}<input class="data-var" type="file" accept=".tsv,.csv"></label></div>
 <p class="hint">${text('信息表首列须与对象 ID 一一对应；spatial_x / spatial_y 可提供真实空间坐标。物种、命名空间和版本来自数据来源，不能猜测。')}</p>
 <label>${text('数据语义声明（JSON，可编辑）')}<textarea class="data-semantics" rows="7">${esc(d.draft?.semantics??JSON.stringify(d.report.semantics,null,2))}</textarea></label>
 <p class="hint">${text('转换不执行 log、插补或基因名合并，也不会将 gene activity 或预测值改成实测 RNA。')}</p></section>`).join('');
 preparedUploads.forEach((d,i)=>{if(!d.draft)return;const el=$(`[data-dataset-index="${i}"]`);el.querySelector('.data-layer').value=d.draft.layer;el.querySelector('.data-axis').value=d.draft.axis;el.querySelector('.data-sample').value=d.draft.sample;
  el.querySelector('.data-kind').value=d.draft.kind||'';
  for(const [selector,file] of [['.data-obs',d.draft.obs],['.data-var',d.draft.vars]]){
   if(!file||typeof DataTransfer==='undefined')continue;
   const transfer=new DataTransfer();transfer.items.add(file);el.querySelector(selector).files=transfer.files;
  }
 });
 $$('[data-remove-dataset]').forEach(b=>b.onclick=()=>{captureDataInputs();preparedUploads.splice(Number(b.dataset.removeDataset),1);renderDataInputs();$('#prepare-data').disabled=!preparedUploads.length;});
 $$('.data-kind').forEach(select=>select.onchange=()=>{if(!select.value)return;const field=select.closest('.data-dataset').querySelector('.data-semantics');let old={};try{old=JSON.parse(field.value);}catch{}field.value=JSON.stringify({...old,...semanticsDefaults[select.value],species:old.species||'',feature_namespace:old.feature_namespace||'',feature_version:old.feature_version||''},null,2);});
}
$('#prepare-data').onclick=async()=>{setDataBusy(true);captureDataInputs();$('#data-error').textContent='';$('#data-results').innerHTML='';preparedRequest=null;try{const datasets=[];for(const [i,d] of preparedUploads.entries()){const element=$(`[data-dataset-index="${i}"]`),obs=element.querySelector('.data-obs').files[0]||(typeof DataTransfer==='undefined'?d.draft?.obs:undefined),vars=element.querySelector('.data-var').files[0]||(typeof DataTransfer==='undefined'?d.draft?.vars:undefined);datasets.push({upload_id:d.upload.id,layer:element.querySelector('.data-layer').value,axis:element.querySelector('.data-axis').value,semantics:JSON.parse(element.querySelector('.data-semantics').value),sample_id:element.querySelector('.data-sample').value,obs_upload_id:obs?(await upload(obs)).id:null,var_upload_id:vars?(await upload(vars)).id:null});}preparationResult=await api('/data/prepare',{method:'POST',body:{datasets,goal:$('#prepare-goal').value}});renderMatches();}catch(e){$('#data-error').textContent=e.message;}finally{setDataBusy(false);}};
function renderMatches(){const r=preparationResult;$('#data-results').innerHTML=`${BioPackI18n.markup("<section class=\"paper-panel data-matches\"><span class=\"eyebrow\">PREPARED & TRACEABLE</span><h2>数据已转换，选择分析用法</h2><p>")}${r.datasets.length}${BioPackI18n.markup(" 份矩阵已保留为独立文件。原文件未覆盖；可下载转换记录与结果。</p><button id=\"data-downloads\" class=\"secondary\">转换结果与记录 ↓</button><div id=\"data-download-list\" hidden></div><p class=\"hint\">当前匹配已安装方法；没有匹配项时可提交新的论文或仓库。目标描述保留在记录中，兼容性依据接口和数据检查。</p>")}${r.matches.length?`${BioPackI18n.markup("<label for=\"data-match\">可匹配的功能</label><select id=\"data-match\"><option value=\"\">请选择</option>")}${r.matches.map((m,i)=>`<option value="${i}">${esc(m.name+' / '+m.task_name)}${m.missing_inputs.length?BioPackI18n.t(" · 缺少 ")+esc(m.missing_inputs.join(', ')):''}</option>`).join('')}</select><div id="data-match-detail"></div>`:BioPackI18n.markup("<p>没有与当前数据语义相符的已安装功能。请核对模态、尺度、观测单位，或封装新方法。</p>")}</section>`;
 $('#data-downloads').onclick=async()=>{const target=$('#data-download-list');target.hidden=!target.hidden;if(!target.hidden)await artifactList('prepared:'+r.prepared_id,target);};if($('#data-match'))$('#data-match').onchange=showMatch;
}
function showMatch(){preparedRequest=null;const m=preparationResult.matches[Number($('#data-match').value)];if($('#data-match').value===''){$('#data-match-detail').innerHTML='';return;}
 $('#data-match-detail').innerHTML=`<h3>${esc(m.name+' / '+m.task_name)}</h3><p class="mono">${esc(m.contract_id)}</p><p class="hint">${esc(m.notice)}</p>${m.roles.map(r=>`${BioPackI18n.markup("<label>输入角色：")}${esc(r.role)}${r.required?BioPackI18n.t("（必需）"):BioPackI18n.t("（可选）")}<select data-bind-role="${esc(r.role)}"><option value="">${r.candidates.length?BioPackI18n.t("选择已准备的数据"):BioPackI18n.t("缺少兼容数据")}</option>${r.candidates.map(id=>`<option value="${id}">${esc(preparationResult.datasets.find(d=>d.id===id).name)} · ${id}</option>`).join('')}</select></label>`).join('')}${BioPackI18n.markup("<label>算法参数（按接口填写）<textarea id=\"data-parameters\" rows=\"6\">")}${esc(JSON.stringify(m.parameters,null,2))}${BioPackI18n.markup("</textarea></label><details><summary>参数类型和允许范围</summary><pre>")}${esc(JSON.stringify(m.parameter_schema,null,2))}</pre></details><p id="data-match-error" class="form-error" role="alert"></p><button id="data-make-request" class="primary" ${m.missing_inputs.length?'disabled':''}>${BioPackI18n.markup("校验并生成标准请求 →</button><div id=\"data-ready\"></div>")}`;
 $$('[data-bind-role]').forEach(select=>{const role=m.roles.find(r=>r.role===select.dataset.bindRole);if(role.candidates.length===1)select.value=role.candidates[0];});
 $('#data-make-request').onclick=async()=>{const b=$('#data-make-request');b.disabled=true;$('#data-match-error').textContent='';try{const bindings={};$$('[data-bind-role]').forEach(s=>{if(s.value)bindings[s.dataset.bindRole]=s.value;});preparedRequest=await api('/data/request',{method:'POST',body:{prepared_id:preparationResult.prepared_id,entry_id:m.entry_id,bindings,parameters:JSON.parse($('#data-parameters').value)}});$('#data-ready').innerHTML=BioPackI18n.markup("<p>完整输入与跨文件语义校验已通过。可以运行或下载这份请求。</p><button id=\"data-run\" class=\"primary\">使用这些数据运行 Docker ↗</button><button id=\"data-request-download\" class=\"secondary\">下载标准请求 ↓</button>");$('#data-request-download').onclick=()=>downloadText('job.json',JSON.stringify(preparedRequest.request,null,2),'application/json');$('#data-run').onclick=async()=>{const b=$('#data-run');b.disabled=true;try{const j=await api('/jobs',{method:'POST',body:{mode:'run',bundle_id:m.entry_id,validation:'uploaded',request_ids:[preparedRequest.request_id],data_ids:preparedRequest.data_ids,runtime:'docker'}});activeJob=j.id;showView('jobs');}catch(e){$('#data-match-error').textContent=e.message;b.disabled=false;}};}catch(e){$('#data-match-error').textContent=e.message;}finally{b.disabled=false;}};
}

async function loadPreparationHistory(){const rows=await api('/data/preparations');$('#data-history').innerHTML=rows.map(r=>`<div class="workflow-row"><div><h3>${esc(r.goal||BioPackI18n.t("数据准备"))}</h3><p class="hint">${esc(r.datasets.map(d=>d.name).join(' / '))} · ${r.prepared_id.slice(0,8)}</p>${badge(r.status)}</div><button class="secondary" data-resume-preparation="${r.prepared_id}" ${r.status==='passed'?'':'disabled'}>${BioPackI18n.markup("继续匹配方法</button></div>")}`).join('')||BioPackI18n.markup("<p>还没有准备记录。</p>");$$('[data-resume-preparation]').forEach(b=>b.onclick=async()=>{try{preparationResult=await api('/data/preparations/'+b.dataset.resumePreparation);preparedRequest=null;renderMatches();}catch(e){notice(e.message);}});}

function captureDataInputs(){preparedUploads.forEach((d,i)=>{const el=$(`[data-dataset-index="${i}"]`);if(!el)return;d.draft={kind:el.querySelector('.data-kind').value,semantics:el.querySelector('.data-semantics').value,layer:el.querySelector('.data-layer').value,axis:el.querySelector('.data-axis').value,sample:el.querySelector('.data-sample').value,obs:el.querySelector('.data-obs').files[0]||(typeof DataTransfer==='undefined'?d.draft?.obs:undefined),vars:el.querySelector('.data-var').files[0]||(typeof DataTransfer==='undefined'?d.draft?.vars:undefined)};});}

// Extend the existing converter; format and scientific checks remain unchanged.
const renderPreparedMatches=renderMatches;
renderMatches=function(){renderPreparedMatches();const id=preparationResult.prepared_id;const panel=document.createElement('section');panel.className='paper-panel data-matches';panel.id='data-knowledge';panel.innerHTML=BioPackI18n.markup('<h2>根据数据查找方法</h2><p>正在检索本地方法索引…</p>');$('#data-results').append(panel);api('/data/preparations/'+id+'/recommendations').then(r=>{if(preparationResult?.prepared_id!==id)return;panel.innerHTML=BioPackI18n.markup('<h2>根据数据查找方法</h2><p class="hint">以下是文献候选，需补齐参考、版本和其他前提；只有通过具体接口检查后才可执行。</p>')+(r.recommendations||[]).map(m=>`<div class="workflow-row"><div><h3>${esc(m.method_name)}</h3><p>${esc(m.main_use)}</p><p class="hint">${esc(m.assessment.requirements.join(' / '))}</p></div><a href="/preparation.html#knowledge" class="secondary">${esc(BioPackI18n.t('查看索引依据'))}</a></div>`).join('')+(r.questions||[]).map(q=>`<p>${esc(q)}</p>`).join('');if(r.excluded?.length)panel.innerHTML+=`<details><summary>${esc(BioPackI18n.t('被数据条件排除的方法'))}</summary>${r.excluded.map(m=>`<p>${esc(m.method_name)}: ${esc(m.assessment.blocking_reasons.join(' / '))}</p>`).join('')}</details>`;}).catch(e=>{panel.textContent=e.message;});};
const dataReadyObserver=new MutationObserver(()=>{if(!preparedRequest||!$('#data-ready')||$('#data-benchmark'))return;const b=document.createElement('button');b.id='data-benchmark';b.className='secondary';b.type='button';b.setAttribute('data-i18n','用于 Benchmark 准备');b.textContent=BioPackI18n.t('用于 Benchmark 准备');b.onclick=()=>{sessionStorage.setItem('biopack.benchmarkDraft',JSON.stringify(preparedRequest));location.href='/preparation.html#benchmark';};$('#data-ready').append(b);});
dataReadyObserver.observe($('#data-results'),{childList:true,subtree:true});

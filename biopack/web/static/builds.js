'use strict';

const buildHistory = (() => {
  const en={
    builds:'Build history',historyIntro:'Projects in this workspace, ordered by recent activity.',
    searchProjects:'Find a project',findBuild:'Name, source or goal',refreshBuilds:'Refresh',
    activeBuilds:'Active',attentionBuilds:'Needs review',openBuild:'Continue packaging',renameBuild:'Rename',
    buildRuns:'Builds',projectEmpty:'No builds yet. Open the project to add materials and start a build.',
    projectMissing:'This record is unavailable in this workspace.',noMatch:'No matching projects.',
    noProjects:'No projects in this workspace.',draft:'Draft',briefLog:'Activity',submittedAt:'Submitted',
    passed:'Passed',partial:'Partial',preparing:'Preparing',rejected:'Rejected',cancelling:'Cancelling',
    not_run:'Not run',start:'Packaging started',buildEvent:'Build attempt',finish:'Finished',
    shared_environment_split:'Shared environment split',reused_capability:'Existing method reused',
    delivered:'Delivery created',starting:'Starting',classifying:'Identifying methods',
    generating_building_testing:'Generating, building and testing',resolving_sources:'Reading sources',
    replies:'Model responses',identified:'Method identification complete',imageFiles:'Image downloads',
    otherFiles:'Supporting files',noImage:'No exported image for this build.',fileWait:'Files appear when the build finishes.',fileError:'Unable to read this delivery. Check the original job files.',
    sourcesLabel:'Sources',showLibrary:'View in library',exitCode:'Exit code',invalidName:'Enter a project name.',
    E_PRIVATE_DETAIL:'Sensitive error details omitted.',projectName:'Project name'
  };
  const zh={
    builds:'封装记录',historyIntro:'按最近活动排列当前工作区的项目，选择一次封装查看进度和文件。',
    searchProjects:'查找项目',findBuild:'项目名称、来源或封装目标',refreshBuilds:'刷新',
    activeBuilds:'进行中',attentionBuilds:'需关注',openBuild:'继续封装',renameBuild:'重命名',
    buildRuns:'历次封装',projectEmpty:'还没有封装记录。点击「继续封装」添加材料并启动封装。',
    projectMissing:'当前工作区中找不到这条记录。',noMatch:'没有符合条件的项目。',
    noProjects:'这个工作区还没有项目。',draft:'草稿',briefLog:'封装简报',submittedAt:'提交任务',
    passed:'通过',partial:'部分完成',preparing:'准备中',rejected:'未受理',cancelling:'取消中',
    not_run:'未执行',start:'开始封装',buildEvent:'构建尝试',finish:'封装结束',
    shared_environment_split:'拆分共享环境',reused_capability:'复用已有方法',delivered:'生成交付文件',
    starting:'正在启动',classifying:'识别方法',generating_building_testing:'生成、构建和测试',
    resolving_sources:'读取来源',replies:'模型响应次数',identified:'已完成方法识别',imageFiles:'镜像下载',
    otherFiles:'配套文件',noImage:'本次封装没有可下载的镜像。',fileWait:'封装结束后会在这里列出可下载文件。',fileError:'无法读取这次交付的文件，请检查原任务目录。',
    sourcesLabel:'来源',showLibrary:'在镜像库查看',exitCode:'退出码',invalidName:'请输入项目名称。',
    E_PRIVATE_DETAIL:'已省略包含敏感信息的错误详情。',projectName:'项目名称'
  };
  let rows=[], filter='all', current, requested, serial=0, timer, pageKey;
  const active=status=>['preparing','queued','running','cancelling'].includes(status);
  const attention=status=>['failed','blocked','rejected','partial','interrupted'].includes(status);
  const date=value=>new Date(value*1000).toLocaleString(state.locale,{
    year:'numeric',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});
  const mode=b=>t(b.tool==='environment_build'?'environmentBuild':'standardBuild');
  const itemUrl=(p,b)=>'#builds/'+p.id+(b?'/'+b.id:'');
  function badge(status){
    const color=active(status)?'live':attention(status)?'review':status==='passed'?'ok':'neutral';
    return node('span',t(status),'build-state '+color);
  }
  function matching(){
    const query=$('#project-search').value.trim().toLowerCase();
    return rows.filter(p=>{
      const match=filter==='all'||(filter==='active'?p.builds.some(b=>active(b.status)):attention(p.builds[0]?.status));
      return match&&(!query||[p.title,...p.sources,...p.builds.map(b=>b.goal)].join(' ').toLowerCase().includes(query));
    });
  }
  function list(items){
    const root=clear($('#history-list'));
    if(!items.length)root.append(node('p',t(rows.length?'noMatch':'noProjects'),'hint'));
    for(const p of items){
      const b=p.builds.find(x=>active(x.status))||p.builds[0];
      const a=link('',itemUrl(p));
      a.className='project-row';
      if(p===current)a.setAttribute('aria-current','true');
      const top=node('div',undefined,'build-between');
      top.append(node('strong',p.title),badge(b?.status||'draft'));
      a.append(top);
      if(p.sources.length||b?.goal)a.append(node('span',p.sources.join(' · ')||b.goal,'project-sources'));
      a.append(node('small',date(p.updated)+' · '+(state.locale==='en'?p.builds.length+' builds':p.builds.length+' 次封装')));
      root.append(a);
    }
  }
  function projects(p,selected){
    const root=clear($('#history-panel'));
    if(!p){
      root.append(node('p',t(rows.length?'noMatch':'noProjects'),'empty'));
      return;
    }
    const header=node('div',undefined,'build-between project-header');
    const heading=node('div');
    heading.append(node('h2',p.title));
    if(p.sources.length)heading.append(node('p',t('sourcesLabel')+' · '+p.sources.join(' · '),'hint'));
    const controls=node('div',undefined,'actions');
    const rename=node('button',t('renameBuild'),'secondary');
    rename.onclick=async()=>{
      const name=window.prompt(t('projectName'),p.title);
      if(name===null||name.trim()===p.title)return;
      if(!name.trim())return notice(t('invalidName'));
      try{
        const updated=await api('/api/projects/'+p.id,{title:name.trim()},'PUT');
        const option=Array.from($('#project-picker').options).find(o=>o.value===p.id);
        if(option)option.textContent=updated.title;
        $('#project-search').value='';
        refresh();
      }catch(err){fail(err)}
    };
    const resume=node('button',t('openBuild'));
    resume.onclick=async()=>{
      resume.disabled=true;
      try{
        await loadProjects(p.id);
        if(current?.id===p.id&&state.project===p.id)location.hash='packaging';
      }catch(err){fail(err)}finally{resume.disabled=false}
    };
    controls.append(rename,resume);
    header.append(heading,controls);
    root.append(header);
    if(!selected){
      root.append(node('p',t('projectEmpty'),'empty'));
      return;
    }
    const h=node('h3',t('buildRuns')+' · '+p.builds.length);
    const runs=node('div',undefined,'run-list');
    for(const [i,b] of p.builds.entries()){
      const row=link('',itemUrl(p,b));
      row.className='run-row';
      if(b===selected)row.setAttribute('aria-current','true');
      row.append(node('strong','#'+(p.builds.length-i)),node('span',mode(b)),node('time',date(b.created)),badge(b.status));
      runs.append(row);
    }
    root.append(h,runs);
    const detail=node('div',undefined,'run-detail');
    detail.id='history-detail';
    detail.setAttribute('aria-live','polite');
    detail.append(node('p',t('working'),'hint'));
    root.append(detail);
    const chosen=runs.querySelector('[aria-current]');
    if(chosen.offsetTop+chosen.offsetHeight>runs.clientHeight)runs.scrollTop=chosen.offsetTop;
  }
  function detail(job,b){
    const root=clear($('#history-detail'));
    const meta=node('div',undefined,'build-between run-heading');
    meta.append(node('strong',date(b.created)),badge(job.status));
    root.append(meta,node('small',t('id')+' · '+job.id,'run-id'));
    if(job.goal||b.goal)root.append(node('p',job.goal||b.goal,'run-goal'));
    const columns=node('div',undefined,'run-columns'), log=node('div'), files=node('div');
    columns.append(log,files);
    root.append(columns);
    log.append(node('h3',t('briefLog')));
    const lines=node('ol',undefined,'run-events');
    const event=(when,message)=>{
      const li=node('li');
      if(when)li.append(node('time',new Date(when*1000).toLocaleTimeString(state.locale,{hour12:false})));
      li.append(node('span',message));
      lines.append(li);
    };
    event(b.created,t('submittedAt'));
    for(const e of job.events){
      const label=e.stage==='build'?t('buildEvent'):t(e.stage);
      event(e.time,[label,e.capability,e.attempt!=null?'#'+e.attempt:'',e.status?t(e.status):'',
        e.returncode!=null?t('exitCode')+' '+e.returncode:''].filter(Boolean).join(' · '));
    }
    if(job.classified)event(null,t('identified'));
    if(job.responses)event(null,t('replies')+' · '+job.responses);
    if(job.events.at(-1)?.stage!=='finish')event(active(job.status)?null:job.updated,t(job.stage||job.status));
    log.append(lines);
    for(const message of job.errors)log.append(node('p',message==='E_PRIVATE_DETAIL'?t(message):message,'error'));
    files.append(node('h3',t('imageFiles')));
    let images=0;
    for(const group of job.deliveries){
      const primary=group.files.filter(f=>/\.(tar|sif)$/i.test(f.name));
      images+=primary.length;
      const section=node('div',undefined,'run-files');
      const heading=node('div',undefined,'build-between');
      heading.append(node('strong',group.title));
      const method=state.methods.find(m=>m.capabilities.some(c=>'entry:'+c.entry_id===group.owner));
      if(method){
        const a=link(t('showLibrary'),'#library/'+method.method_id+'/'+group.owner.slice(6));
        a.onclick=()=>{$('#method-search').value='';$('#scene-filter').value='';$('#task-filter').value='';};
        heading.append(a);
      }
      section.append(heading);
      const render=(container,items)=>{
        const area=node('div');
        container.append(area);
        downloads(area,group.owner,items,true,'').catch(fail);
      };
      render(section,primary);
      const others=group.files.filter(f=>!primary.includes(f));
      if(others.length){
        const more=node('details');
        more.append(node('summary',t('otherFiles')+' · '+others.length));
        render(more,others);
        section.append(more);
      }
      files.append(section);
    }
    if(!images)files.append(node('p',t(job.files_unavailable?'fileError':active(job.status)?'fileWait':'noImage'),'hint'));
  }
  function display(id,jobId){
    const count=++serial;
    const items=matching();
    current=items.find(p=>p.id===id)||items[0];
    list(items);
    if(id&&!rows.some(p=>p.id===id)){
      clear($('#history-panel')).append(node('p',t('projectMissing'),'empty'));
      return;
    }
    const b=jobId&&current?.id===id?current.builds.find(x=>x.id===jobId):current?.builds[0];
    projects(current,b);
    if(!b){
      if(jobId&&current?.id===id)$('#history-panel').lastChild.textContent=t('projectMissing');
      return;
    }
    api('/api/projects/'+current.id+'/builds/'+b.id).then(job=>{
      if(count!==serial)return;
      detail(job,b);
      if(job.deliveries.some(group=>group.owner.startsWith('entry:')&&
          !state.methods.some(m=>m.capabilities.some(c=>'entry:'+c.entry_id===group.owner)))){
        loadMethods().then(()=>{if(count===serial)detail(job,b)}).catch(fail);
      }
    }).catch(err=>{if(count===serial)clear($('#history-detail')).append(node('p',err.message,'error'))});
  }
  async function refresh(){
    if(!pageKey)return;
    clearTimeout(timer);
    const key=pageKey, count=++serial;
    try{
      const projects=await api('/api/projects/overview');
      if(count!==serial||pageKey!==key)return;
      rows=projects;
      display(...requested);
      if(rows.some(p=>p.builds.some(b=>active(b.status))))timer=setTimeout(refresh,5000);
    }catch(err){if(count===serial)fail(err)}
  }
  function route(page,id,job){
    const next=page==='builds'&&state.connected?[state.locale,id,job].join('/'):'';
    if(next===pageKey)return;
    pageKey=next;
    ++serial;
    clearTimeout(timer);
    if(!next){current=null;return}
    requested=[id||state.project,job];
    if(id&&!rows.some(p=>p.id===id))clear($('#history-panel'));
    refresh();
  }
  function install(){
    action('#history-refresh',refresh);
    const filterList=()=>{if(requested&&rows.length)display(...requested)};
    $('#project-search').addEventListener('input',filterList);
    for(const button of $$('#project-filters button')){
      button.onclick=()=>{
        filter=button.dataset.filter;
        for(const b of $$('#project-filters button'))b.setAttribute('aria-pressed',b===button);
        filterList();
      };
    }
  }
  return {en,zh,route,install};
})();

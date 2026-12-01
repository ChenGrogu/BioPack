// One real configured-model call and final screenshots; never executes its suggestions.
const {chromium,expect}=require('@playwright/test');
const fs=require('node:fs'),path=require('node:path');
const [connectionFile,output]=process.argv.slice(2),c=JSON.parse(fs.readFileSync(connectionFile,'utf8'));
fs.mkdirSync(output,{recursive:true});const safe=x=>String(x).replaceAll(c.token,'[REDACTED]');
(async()=>{
 const browser=await chromium.launch(),context=await browser.newContext({viewport:{width:1550,height:1050}}),page=await context.newPage();
 const report={started:new Date().toISOString(),status:'running',errors:[],automatic_suggestion_execution:false};
 const api=async(url)=>{const r=await context.request.get(c.url+url);if(!r.ok())throw Error(url+' '+r.status());return r.json()};
 try{
  await context.request.post(c.url+'/api/session',{headers:{Authorization:'Bearer '+c.token}});
  await page.goto(c.url+'/workbench.html');await expect(page.locator('#workspace')).toBeVisible();
  await page.waitForFunction(()=>!state.busy&&state.session&&state.records.length>0);
  const project=await page.locator('#project').inputValue(),session=await page.locator('#session').inputValue();
  const before=(await api('/api/jobs')).map(j=>j.id);
  await page.locator('#message').fill('请仅根据当前项目中已保存的材料和执行记录，用三条简短要点说明：已经验证了什么、还没验证什么、如何导出结果。不要提交或建议新的分析或构建，不要声称整篇论文已复现。');
  await page.getByRole('button',{name:'获取 Agent 建议',exact:true}).click();
  await expect.poll(async()=>(await api(`/api/projects/${project}/calls?session=${session}`)).some(x=>x.tool==='agent_plan'&&!before.includes(x.job_id)),{timeout:15000}).toBe(true);
  const until=Date.now()+240000;let completed;
  while(Date.now()<until){
   const calls=await api(`/api/projects/${project}/calls?session=${session}`),job=calls.find(x=>x.tool==='agent_plan'&&!before.includes(x.job_id));
   if(job?.job&&!['preparing','queued','running','cancelling'].includes(job.job.status)){completed=job;break}
   await new Promise(r=>setTimeout(r,1200));
  }
  if(!completed)throw Error('Model plan timed out; existing job retained, no resubmission');
  report.job_id=completed.job_id;report.project_id=project;report.session_id=session;report.model_status=completed.job.status;report.model_summary=completed.job.summary;
  expect(completed.job.status).toBe('passed');
  await expect(page.locator('#conversation .message.agent').last()).toBeVisible({timeout:15000});
  const additions=(await api('/api/jobs')).filter(j=>!before.includes(j.id));expect(additions.map(j=>j.id)).toEqual([completed.job_id]);
  const imported=page.locator('summary').filter({hasText:'导入材料'});if(await imported.isVisible())await imported.click();
  const calls=await api(`/api/projects/${project}/calls?session=${session}`),analysis=calls.find(x=>x.tool==='method_run'&&x.job?.status==='passed');
  await page.locator('#jobs .job').filter({hasText:analysis.job_id}).click();
  await expect(page.locator('#job-detail')).toContainText('状态 passed');
  expect(await page.evaluate(()=>getComputedStyle(document.body).backgroundColor)).toBe('rgb(255, 255, 255)');
  await page.screenshot({path:path.join(output,'workbench.png'),fullPage:false});
  report.screenshot_job_id=analysis.job_id;report.status='passed';
 }catch(e){report.status='failed';report.errors.push(safe(e.stack));await page.screenshot({path:path.join(output,'failure.png'),fullPage:false}).catch(()=>{});}
 finally{report.finished=new Date().toISOString();fs.writeFileSync(path.join(output,'report.json'),JSON.stringify(report,null,2));await browser.close();console.log(JSON.stringify(report));if(report.status!=='passed')process.exitCode=1;}
})();

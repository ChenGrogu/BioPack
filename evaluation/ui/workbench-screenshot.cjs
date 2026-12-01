// Read-only capture of an already completed project; never submits a job.
const {chromium,expect}=require('@playwright/test');
const fs=require('node:fs'),path=require('node:path');
const [connectionFile,output]=process.argv.slice(2),c=JSON.parse(fs.readFileSync(connectionFile,'utf8'));
fs.mkdirSync(output,{recursive:true});
(async()=>{const browser=await chromium.launch(),context=await browser.newContext({viewport:{width:1550,height:1050}}),page=await context.newPage();
 const api=async(url)=>(await context.request.get(c.url+url)).json();
 try{
  await context.request.post(c.url+'/api/session',{headers:{Authorization:'Bearer '+c.token}});
  const before=(await api('/api/jobs')).map(j=>j.id).sort();
  await page.goto(c.url+'/workbench.html');await page.waitForFunction(()=>!state.busy&&state.session&&state.records.length>0);
  const project=await page.locator('#project').inputValue(),session=await page.locator('#session').inputValue();
  const calls=await api(`/api/projects/${project}/calls?session=${session}`),plan=calls.find(x=>x.tool==='agent_plan'&&x.job?.status==='passed');
  expect(plan).toBeTruthy();await expect(page.locator('#conversation .message.agent').last()).toContainText(plan.job.summary.plan.answer,{timeout:15000});
  await expect(page.locator('#jobs .job').filter({hasText:plan.job_id})).toContainText('passed');
  await page.locator('summary').filter({hasText:'导入材料'}).click();
  const analysis=calls.find(x=>x.tool==='method_run'&&x.job?.status==='passed');
  await page.locator('#jobs .job').filter({hasText:analysis.job_id}).click();await expect(page.locator('#job-detail')).toContainText('状态 passed');
  await page.screenshot({path:path.join(output,'workbench.png'),fullPage:false});
  expect((await api('/api/jobs')).map(j=>j.id).sort()).toEqual(before);
  fs.writeFileSync(path.join(output,'report.json'),JSON.stringify({status:'passed',job_ids_unchanged:true,model_job_id:plan.job_id,analysis_job_id:analysis.job_id,scope:'Read-only screenshot of completed actual tasks'},null,2));
  console.log('passed');
 }catch(e){console.error(String(e.stack).replaceAll(c.token,'[REDACTED]'));process.exitCode=1;}finally{await browser.close();}
})();

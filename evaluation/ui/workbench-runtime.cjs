// A native SIF analysis and queued-job cancellation through the real workbench.
const {chromium,expect}=require('@playwright/test');
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const [connectionFile,previousReport,output]=process.argv.slice(2);
const connection=JSON.parse(fs.readFileSync(connectionFile,'utf8')),previous=JSON.parse(fs.readFileSync(previousReport,'utf8'));
fs.mkdirSync(output,{recursive:true});
const safe=value=>String(value).replaceAll(connection.token,'[REDACTED]');
const delay=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const browser=await chromium.launch(),context=await browser.newContext({viewport:{width:1550,height:1050}}),page=await context.newPage();
 const p=previous.project_id,s=previous.session_id,endpoint='/api/projects/'+p;
 const report={started:new Date().toISOString(),status:'running',project_id:p,session_id:s,scope:'Actual existing method execution; no new image build or original-method comparison',errors:[]};
 const api=async(method,url,data)=>{const r=await context.request.fetch(connection.url+url,{method,data,headers:{Authorization:'Bearer '+connection.token}});if(!r.ok())throw Error(url+' '+r.status()+' '+await r.text());return r.json()};
 const invoke=(tool,args)=>api('POST',endpoint+'/calls',{session_id:s,request_id:crypto.randomUUID(),tool,arguments:args});
 const job=id=>api('GET',endpoint+'/jobs/'+id);
 async function until(id,predicate,timeout){const start=Date.now();while(Date.now()-start<timeout){const j=await job(id);if(predicate(j))return j;await delay(600)}throw Error('Timed out waiting for '+id)}
 try{
  await api('POST','/api/session');await page.goto(connection.url+'/workbench.html');await expect(page.locator('#workspace')).toBeVisible();
  if(await page.locator('#project').inputValue()!==p)await page.locator('#project').selectOption(p);
  const calls=await api('GET',endpoint+'/calls?session='+s),original=calls.find(c=>c.tool==='method_run'&&c.args.runtime==='docker'&&c.job?.status==='passed');
  if(!original)throw Error('No successful real Docker analysis found');
  const submitted=await invoke('method_run',{...original.args,runtime:'singularity',previous_job_id:original.job_id});report.sif_job_id=submitted.job_id;
  await until(submitted.job_id,j=>j.status==='running'||!['queued','preparing'].includes(j.status),60000);
  const queued=await invoke('method_run',{...original.args,previous_job_id:original.job_id});report.cancel_job_id=queued.job_id;
  const beforeCancel=await job(queued.job_id);report.status_before_cancel=beforeCancel.status;
  await page.locator('#jobs .job').filter({hasText:queued.job_id}).click({timeout:15000});
  await page.getByRole('button',{name:'取消任务',exact:true}).click();
  const cancelled=await until(queued.job_id,j=>j.status==='cancelled',20000);report.cancelled_status=cancelled.status;
  const completed=await until(submitted.job_id,j=>!['preparing','queued','running','cancelling'].includes(j.status),240000);
  report.sif_status=completed.status;report.summary=completed.summary;expect(completed.status).toBe('passed');
  await page.locator('#jobs .job').filter({hasText:submitted.job_id}).click();await page.getByRole('button',{name:'查看并导出结果',exact:true}).click();
  await expect(page.locator('#downloads .file').first()).toBeVisible();
  await page.screenshot({path:path.join(output,'workbench-result.png'),fullPage:true});
  const before=(await api('GET','/api/jobs')).map(j=>j.id).sort();await page.reload();await expect(page.locator('#workspace')).toBeVisible();
  expect((await api('GET','/api/jobs')).map(j=>j.id).sort()).toEqual(before);report.reload_did_not_submit=true;
  report.status='passed';
 }catch(e){report.status='failed';report.errors.push(safe(e.stack));await page.screenshot({path:path.join(output,'failure.png'),fullPage:true}).catch(()=>{});}
 finally{report.finished=new Date().toISOString();fs.writeFileSync(path.join(output,'report.json'),JSON.stringify(report,null,2));await browser.close();console.log(JSON.stringify(report));if(report.status!=='passed')process.exitCode=1;}
})();

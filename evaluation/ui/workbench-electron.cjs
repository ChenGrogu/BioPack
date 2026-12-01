// Attaches to a real existing service. Does not own its lifecycle.
const {_electron:electron}=require('playwright');
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const [binary,main,connectionFile,out]=process.argv.slice(2);const connection=JSON.parse(fs.readFileSync(connectionFile,'utf8'));
fs.mkdirSync(out,{recursive:true});
const safe=value=>String(value).replaceAll(connection.token,'[REDACTED]');
(async()=>{let desktop;const report={started:new Date().toISOString(),scope:'Desktop development, not a GPB benchmark'};try{
 desktop=await electron.launch({executablePath:binary,args:[main,'--connection',connectionFile],timeout:60000});
 const page=await desktop.firstWindow();await page.locator('#workspace').waitFor({state:'visible',timeout:20000});
 await page.locator('#records .record').first().waitFor();await page.locator('#jobs .job').filter({hasText:'method_run'}).first().click();
 await page.locator('#job-detail').getByRole('button',{name:'查看并导出结果'}).waitFor();
 report.project_records_restored=await page.locator('#records .record').count();
 report.webPreferences=await desktop.evaluate(({BrowserWindow})=>{const w=BrowserWindow.getAllWindows()[0],p=w.webContents.getLastWebPreferences();return {nodeIntegration:p.nodeIntegration,contextIsolation:p.contextIsolation,sandbox:p.sandbox,webSecurity:p.webSecurity}});
 report.rendererNode=await page.evaluate(()=>typeof window.require);report.tokenInURL=page.url().includes(connection.token);
 report.electron=await desktop.evaluate(()=>process.versions.electron);
 if(process.argv.includes('--run')){
  const headers={Authorization:'Bearer '+connection.token,'Content-Type':'application/json'};
  const project=await page.locator('#project').inputValue(),session=await page.locator('#session').inputValue();
  const endpoint=connection.url+'/api/projects/'+project;
  const calls=await (await fetch(endpoint+'/calls',{headers})).json();const previous=calls.find(c=>c.tool==='method_run'&&c.args.runtime==='docker');
  const submitted=await (await fetch(endpoint+'/calls',{method:'POST',headers,body:JSON.stringify({session_id:session,request_id:crypto.randomUUID(),tool:'method_run',arguments:{...previous.args,previous_job_id:previous.job_id}})})).json();
  report.background_job={project_id:project,job_id:submitted.job_id};
  for(let i=0;i<40;i++){const j=await (await fetch(endpoint+'/jobs/'+submitted.job_id,{headers})).json();if(j.status==='running'){report.status_at_close=j.status;break}await new Promise(r=>setTimeout(r,500))}
  await page.locator('#jobs .job').filter({hasText:submitted.job_id}).click();
 }
 await page.screenshot({path:path.join(out,'electron-workbench.png'),fullPage:true});
 await desktop.close();desktop=null;
 if(report.background_job){
  const {project_id,job_id}=report.background_job,headers={Authorization:'Bearer '+connection.token};
  for(let i=0;i<120;i++){const j=await (await fetch(connection.url+'/api/projects/'+project_id+'/jobs/'+job_id,{headers})).json();if(!['preparing','queued','running','cancelling'].includes(j.status)){report.background_result={status:j.status,summary:j.summary};break}await new Promise(r=>setTimeout(r,1000))}
 }
 // Close/reopen must not create projects or submit work.
 const headers={Authorization:'Bearer '+connection.token};
 const before=await (await fetch(connection.url+'/api/jobs',{headers})).json();
 desktop=await electron.launch({executablePath:binary,args:[main,'--connection',connectionFile],timeout:60000});
 const again=await desktop.firstWindow();await again.locator('#workspace').waitFor({state:'visible'});
 const after=await (await fetch(connection.url+'/api/jobs',{headers})).json();
 report.reconnect_same_jobs=JSON.stringify(before.map(x=>x.id).sort())===JSON.stringify(after.map(x=>x.id).sort());
 await desktop.close();desktop=null;
 report.backend_alive_after_close=(await fetch(connection.url+'/api/projects',{headers})).ok;
 report.status=report.reconnect_same_jobs&&report.backend_alive_after_close&&report.rendererNode==='undefined'&&!report.tokenInURL&&(!report.background_job||(report.status_at_close==='running'&&report.background_result?.status==='passed'))?'passed':'failed';
}catch(e){report.status='failed';report.error=safe(e.stack)}finally{if(desktop)await desktop.close();report.finished=new Date().toISOString();fs.writeFileSync(path.join(out,'report.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report));if(report.status!=='passed')process.exitCode=1}})();

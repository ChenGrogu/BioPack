// Run against a test service with two matching deliveries and a third with
// the same interface ID, but a different frozen definition. No analysis run.
const {chromium,expect}=require('@playwright/test');
const fs=require('node:fs'),path=require('node:path');
const [connection,request,data,out]=process.argv.slice(2);
const c=JSON.parse(fs.readFileSync(connection,'utf8'));
if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(c.url))throw Error('Expected local test service');
const cid=JSON.parse(fs.readFileSync(request,'utf8')).contract_id;
fs.mkdirSync(out,{recursive:false});
(async()=>{
 const browser=await chromium.launch(),page=await browser.newPage({viewport:{width:1450,height:1030}});
 const l=s=>page.locator(s),report={errors:[],submissions:0,uploads:0};
 try{
  page.on('pageerror',e=>report.errors.push(e.message));
  page.on('request',r=>{if(r.method()==='POST'){
    if(r.url().endsWith('/api/benchmarks'))report.submissions++;
    if(r.url().endsWith('/api/uploads'))report.uploads++;
  }});
  await page.request.post(c.url+'/api/session',{headers:{Authorization:'Bearer '+c.token}});
  const get=async endpoint=>(await page.request.get(c.url+'/api/'+endpoint)).json();
  const before=await get('jobs');
  const entries=(await get('bundles')).filter(b=>b.contract_id===cid&&b.benchmark_compatible);
  const groups=new Map();
  for(const b of entries){
   const key=b.frozen_definition_sha256;
   if(!groups.has(key))groups.set(key,[]);
   groups.get(key).push(b);
  }
  const pair=[...groups.values()].find(g=>new Set(g.map(b=>b.default_title)).size>=2) || [...groups.values()].find(g=>new Set(g.map(b=>b.tool_id)).size>=2);
  expect(groups.size).toBeGreaterThan(1);expect(pair).toBeTruthy();
  report.groups=Object.fromEntries([...groups.entries()].map(([key,l])=>[key,l.map(b=>b.tool_id)]));
  const first=pair[0],second=pair.find(b=>b.tool_id!==first.tool_id),foreign=entries.find(b=>b.frozen_definition_sha256!==first.frozen_definition_sha256);
  const box=b=>l('#benchmark-methods input[value="'+b.entry_id+'"]');
  await page.goto(c.url+'/preparation.html#benchmark');
  await l('#existing-benchmark > summary').click();await l('#benchmark-contract').selectOption(cid);
  await box(foreign).check();await expect(box(first)).toBeDisabled();await expect(box(second)).toBeDisabled();
  await l('[data-locale="zh-CN"]').click();await expect(box(foreign)).toBeChecked();
  await expect(l('#benchmark-methods')).toContainText('不同的输入输出规范');
  await expect(box(first)).toBeDisabled();
  await l('#benchmark-methods').evaluate(e=>e.scrollIntoView({block:'center'}));
  await page.screenshot({path:path.join(out,'mixed.png')});
  await box(foreign).uncheck();await expect(box(first)).toBeEnabled();await box(first).check();
  await expect(box(foreign)).toBeDisabled();await expect(box(second)).toBeEnabled();await box(second).check();
  await l('[data-locale=en]').click();await expect(box(first)).toBeChecked();await expect(box(second)).toBeChecked();
  await expect(l('#benchmark-methods')).toContainText('different specifications');
  await expect(box(foreign)).toBeDisabled();
  expect(report.submissions).toBe(0);expect(report.uploads).toBe(0);
  await l('#benchmark-requests').setInputFiles(request);await l('#benchmark-data').setInputFiles(data);
  const [response]=await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/benchmarks')&&r.request().method()==='POST'),l('#benchmark-submit').click()]);
  const doc=await response.json();report.result={status:doc.status,id:doc.id,detail:doc.detail,methods:doc.methods?.map(m=>m.tool_id),digest:first.frozen_definition_sha256};
  expect(doc.status).toBe('passed');expect(doc.scientific_execution).toBe('not_run');
  expect(doc.methods.every(m=>m.frozen_definition_sha256===first.frozen_definition_sha256)).toBeTruthy();
  expect(report.submissions).toBe(1);expect(report.uploads).toBe(2);expect(report.errors).toEqual([]);
  expect((await get('jobs')).map(j=>j.id)).toEqual(before.map(j=>j.id));
  await l('.prep-receipt').scrollIntoViewIfNeeded();await page.screenshot({path:path.join(out,'passed.png')});
  report.status='passed';
 }catch(e){report.status='failed';report.error=String(e).replaceAll(c.token,'[redacted]').slice(0,520);process.exitCode=1}
 finally{fs.writeFileSync(path.join(out,'report.json'),JSON.stringify(report,null,2));console.log(report);await browser.close()}
})();

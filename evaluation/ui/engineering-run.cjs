// Exercise the production library dialog and queue with a real delivered image.
const {chromium}=require('playwright');
const {expect}=require('@playwright/test');
const fs=require('node:fs/promises');const path=require('node:path');const os=require('node:os');
(async()=>{
 const root=process.env.BIOPACK_RELEASE_DIR||'D:/BioPack/engineering-release-20261124';
 const connectionPath=path.join(os.homedir(),'.biopack/connection.json');
 const c=JSON.parse(await fs.readFile(connectionPath,'utf8'));
 const browser=await chromium.launch();const page=await browser.newPage({viewport:{width:1440,height:1000}});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 try{
  for(let attempt=0;attempt<30;attempt++){
   try{if((await page.request.get(c.url,{timeout:2000})).ok())break;}catch{}
   await new Promise(resolve=>setTimeout(resolve,1000));
  }
  await page.goto(c.url);await page.locator('#connection-file').setInputFiles(connectionPath);
  await expect(page.locator('#connection-status')).toHaveText('本地服务已连接',{timeout:45000});
  const response=await page.request.get(c.url+'/api/methods',{headers:{Authorization:'Bearer '+c.token}});
  const methods=await response.json();const method=methods.find(m=>m.capabilities.some(t=>t.tool_id==='scanpy_rna_counts_qc'));
  expect(method).toBeTruthy();const entry=method.capabilities.find(t=>t.tool_id==='scanpy_rna_counts_qc');
  expect(entry.example_source).toBe('bundle_validation');
  await page.locator('.nav[data-view=library]').click();
  const card=page.locator('[data-method-card="'+method.method_id+'"]');await expect(card).toBeVisible({timeout:30000});
  const run=page.locator('[data-run-entry="'+entry.entry_id+'"]');
  for(const tab of await card.locator('[data-use]').all()){
   await tab.click();
   if(await run.count())break;
  }
  // Open actual version selectors if this method has historical deliveries.
  for(let i=0;i<12 && !await run.isVisible();i++){
   const summary=card.locator('details:not([open]) > summary:visible').first();
   if(!await summary.count())break;await summary.click();
  }
  await expect(run).toBeVisible();await run.click();
  await expect(page.locator('#run-validation')).toHaveValue('builtin');
  await page.locator('#run-runtime').selectOption('docker');
  const submitted=page.waitForResponse(r=>r.url().endsWith('/api/jobs')&&r.request().method()==='POST');
  await page.locator('#run-form button[type=submit]').click();const job=await (await submitted).json();
  let current;
  await expect.poll(async()=>{
   const r=await page.request.get(c.url+'/api/jobs/'+job.id,{headers:{Authorization:'Bearer '+c.token}});current=await r.json();
   return current.status;
  },{timeout:300000,intervals:[2000,3000,5000]}).toBe('passed');
  await page.screenshot({path:path.join(root,'production-run.png'),fullPage:true});
  expect(errors).toEqual([]);
  await fs.writeFile(path.join(root,'production-run.json'),JSON.stringify({status:'passed',entry_id:entry.entry_id,
   tool_id:entry.tool_id,image_id:entry.image_id,job:current,js_errors:errors,
   scope:'Actual browser library selection, original accepted PBMC request, queue and Docker execution; no mock'},null,2));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});

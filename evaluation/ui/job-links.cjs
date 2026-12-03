// Browser regression against an isolated BioPack service with at least two jobs.
// node job-links.cjs connection.json output-dir [--source-js] [--run-example TOOL_ID]
// The optional example submits one real Docker job. Other checks are read-only.
const {chromium,expect}=require('@playwright/test');
const fs=require('node:fs'),path=require('node:path');
const [connection,output,...flags]=process.argv.slice(2);
const c=JSON.parse(fs.readFileSync(connection,'utf8'));
if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(c.url))throw Error('Expected local test server');
fs.mkdirSync(output,{recursive:false});
(async()=>{
 const browser=await chromium.launch(),page=await browser.newPage({viewport:{width:1500,height:1050}});
 const report={checks:[],errors:[],posts:0,sourceJS:flags.includes('--source-js')};
 const jobs=async()=>await(await page.request.get(c.url+'/api/jobs')).json();
 const check=async(id,label)=>{
   await expect(page.locator('#job-list [aria-pressed=true]')).toHaveAttribute('data-job',id,{timeout:15000});
   await expect(page.locator('#job-detail')).toContainText(id.slice(0,8));
   await expect(page).toHaveURL(c.url+'/#view=jobs&job='+id);
   report.checks.push({label,id});
 };
 try{
  page.on('request',r=>{if(r.method()==='POST'&&r.url()===c.url+'/api/jobs')report.posts++});
  page.on('pageerror',e=>report.errors.push(e.message));
  page.on('response',r=>{if(r.status()>=400)report.errors.push([r.status(),new URL(r.url()).pathname])});
  if(report.sourceJS)for(const file of ['app.js','jobs.js']){
   await page.route(c.url+'/'+file,route=>route.fulfill({path:path.resolve(__dirname,'../../biopack/web/static',file),contentType:'application/javascript'}));
  }
  await page.request.post(c.url+'/api/session',{headers:{Authorization:'Bearer '+c.token}});
  const initial=await jobs(),old=initial.at(-1).id,recent=initial[0].id;
  expect(initial.length).toBeGreaterThanOrEqual(2);
  await page.goto(c.url+'/#view=jobs&job='+old);await check(old,'deep link');
  await page.reload();await check(old,'reload deep link');
  await page.locator('[data-job="'+recent+'"]').click();await check(recent,'select recent');
  await page.locator('[data-job="'+old+'"]').click();await check(old,'select old');
  await page.reload();await check(old,'reload selected job');
  await page.goto(c.url+'/#view=jobs&job='+recent);await check(recent,'same-tab hash change');
  await page.locator('.nav[data-view=library]').click();
  await expect(page).toHaveURL(c.url+'/#view=library');
  await page.locator('.nav[data-view=jobs]').click();await check(recent,'return from library');
  await page.locator('[data-locale="zh-CN"]').click();await check(recent,'language change');
  await page.screenshot({path:path.join(output,'restored.png')});
  expect(report.posts).toBe(0);
  if(flags.includes('--run-example')){
   const tool=flags[flags.indexOf('--run-example')+1];expect(tool).toBeTruthy();
   const methods=await(await page.request.get(c.url+'/api/methods')).json();
   const entry=methods.flatMap(m=>m.capabilities).find(x=>x.tool_id===tool&&x.example_available);
   expect(entry).toBeTruthy();
   await page.locator('.nav[data-view=library]').click();
   await page.locator('[data-run-entry="'+entry.entry_id+'"]').first().click();
   await page.selectOption('#run-validation','builtin');await page.selectOption('#run-runtime','docker');
   const [response]=await Promise.all([page.waitForResponse(r=>r.url()===c.url+'/api/jobs'&&r.request().method()==='POST'),page.click('#run-form button[type=submit]')]);
   expect(response.status()).toBe(201);const {id}=await response.json();
   report.newJob=id;await check(id,'new submission replaces previous selection');
   await page.reload();await check(id,'reload submitted job');
   await expect.poll(async()=>{const j=(await jobs()).find(x=>x.id===id);report.newStatus=j.status;return ['queued','running','preparing'].includes(j.status)},{timeout:180000,intervals:[2000]}).toBe(false);
   expect(report.newStatus).toBe('passed');expect(report.posts).toBe(1);
   await page.reload();await check(id,'reload completed job');
   await page.screenshot({path:path.join(output,'completed.png')});
  }
  expect((await jobs()).length).toBe(initial.length+report.posts);
  expect(report.errors).toEqual([]);report.status='passed';
 }catch(e){report.status='failed';report.error=String(e).replaceAll(c.token,'[redacted]').slice(0,600);process.exitCode=1}
 finally{fs.writeFileSync(path.join(output,'report.json'),JSON.stringify(report,null,2));console.log(report.status,report.checks.length,report.posts,report.newJob,report.error);await browser.close()}
})();

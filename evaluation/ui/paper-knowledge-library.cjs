// Inspect the real library without submitting a model or container job.
const {chromium,expect}=require('@playwright/test');
const fs=require('node:fs/promises'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto');
const base='D:/BioPack/paper-knowledge-20261124';
async function main(){
 const delivery=JSON.parse(await fs.readFile(base+'/library-delivery.json','utf8'));
 const connection=JSON.parse(await fs.readFile(path.join(os.homedir(),'.biopack/connection.json'),'utf8'));
 const browser=await chromium.launch({headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(token=>sessionStorage.setItem('biopack-token',token),connection.token);
 try{
  await page.goto(connection.url+'/#view=library');
  await expect(page.locator('#connection-status')).toHaveText('本地服务已连接');
  const before=await(await page.request.get(connection.url+'/api/jobs')).json();
  const response=await page.request.get(connection.url+'/api/methods');expect(response.ok()).toBe(true);
  const methods=await response.json(),same=methods.filter(m=>m.identity===delivery.method_identity);
  expect(same).toHaveLength(1);const method=same[0];
  expect(method.capabilities).toHaveLength(4);expect(method.usages).toHaveLength(1);
  await page.locator('#library-search').fill('Scanpy');
  const card=page.locator(`[data-method-card="${delivery.method_id}"]`);
  await expect(card).toBeVisible();await expect(card).toContainText('1.9.1');await expect(card).toContainText('1.9.6');
  await expect(card).toContainText('数据盘 I/O 故障未完成');
  await card.locator('summary').filter({hasText:'选择算法与版本'}).click();
  await expect(card.locator('.usage-panel')).toHaveCount(4);
  const checks=[];
  for(const cap of method.capabilities){
   expect(cap.example_available).toBe(true);expect(cap.example_source).toBe('bundle_validation');expect(cap.validation.docker).toBe('passed');expect(cap.has_sif).toBe(true);
   const owner='entry:'+cap.entry_id;
   const list=await(await page.request.get(connection.url+'/api/artifacts',{params:{owner}})).json();
   for(const name of ['bundle.json','image.docker.tar','image.sif','interface.json','run.py'])expect(list.some(x=>x.name===name)).toBe(true);
   const requests=list.filter(x=>/^validation-inputs\/(qc|normalize)-[ab]\.json$/.test(x.name));expect(requests).toHaveLength(2);
   const ticket=await(await page.request.post(connection.url+'/api/download-ticket',{params:{owner,file:requests[0].name}})).json();
   const downloaded=await page.request.get(connection.url+ticket.url);expect(downloaded.ok()).toBe(true);
   const hash=crypto.createHash('sha256').update(await downloaded.body()).digest('hex');
   expect(cap.validation.request_hashes).toContain(hash);
   checks.push({tool:cap.tool_id,downloaded_request_sha256:hash,examples:requests.length,native_runtime_states:{apptainer:cap.validation.apptainer,singularity:cap.validation.singularity}});
  }
  const guide=await(await page.request.get(connection.url+'/api/methods/'+method.method_id+'/guide')).json();
  expect(guide.markdown).toContain('Scanpy');expect(guide.markdown).toContain('没有自动串联');
  await card.locator('[data-run-entry]').first().click();await expect(page.locator('#run-dialog')).toBeVisible();
  await expect(page.locator('#run-validation')).toHaveValue('builtin');await expect(page.locator('#run-validation option[value=builtin]')).toHaveText('本次封装已验证的小数据');
  await page.keyboard.press('Escape');
  await page.screenshot({path:base+'/ui/library-desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:base+'/ui/library-mobile.png',fullPage:true});
  const after=await(await page.request.get(connection.url+'/api/jobs')).json();expect(after.length).toBe(before.length);expect(errors).toEqual([]);
  await fs.writeFile(base+'/ui/library-acceptance.json',JSON.stringify({status:'passed',method_id:method.method_id,checks,page_errors:errors,mobile_width:390,new_jobs:0,scope:'Real production method grouping, examples, file listing/download, guide and run dialog; no new container execution while host storage is blocked'},null,2));
  console.log(JSON.stringify({status:'passed',method_id:method.method_id,bundles:checks.length}));
 }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});

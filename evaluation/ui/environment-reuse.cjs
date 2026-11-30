// Production read-only environment UI check; no model or analytical job submitted.
const {chromium,expect}=require('@playwright/test');
const fs=require('node:fs/promises'),os=require('node:os'),path=require('node:path');
async function main(){
 const out='E:/paper2container/artifacts/environment-reuse-ui';await fs.mkdir(out,{recursive:true});
 const c=JSON.parse(await fs.readFile(path.join(os.homedir(),'.biopack/connection.json'),'utf8'));
 const browser=await chromium.launch({headless:true});const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(t=>sessionStorage.setItem('biopack-token',t),c.token);
 try{
  await page.goto(c.url+'/#view=library');await expect(page.locator('#connection-status')).toHaveText('本地服务已连接');
  await expect(page.locator('#environment-reuse')).toHaveValue('compatible');
  const before=await(await page.request.get(c.url+'/api/jobs')).json();
  await page.locator('.environment-library>summary').click();
  await expect(page.locator('#environment-count')).toContainText('9 个镜像');
  await page.locator('#environment-search').fill('scanpy');await expect(page.locator('.environment-record')).toHaveCount(4);
  await page.locator('.environment-record>summary').first().click();await expect(page.locator('#environment-list')).toContainText('1.9.1');await expect(page.locator('#environment-list')).toContainText('部分版本记录');
  await page.locator('.environment-library summary').filter({hasText:'按依赖条件寻找候选'}).click();
  await page.locator('#environment-pins').fill('scanpy==1.9.1');await page.locator('#environment-match-form button').click();
  await expect(page.locator('#environment-matches')).toContainText('版本条件满足');
  await expect(page.locator('#environment-matches')).toContainText('installed 1.9.6');
  const candidates=await(await page.request.post(c.url+'/api/environments/match',{data:{pip:['scanpy==1.9.1']}})).json();
  expect(candidates.candidates.filter(x=>x.status==='compatible_environment')).toHaveLength(2);
  const after=await(await page.request.get(c.url+'/api/jobs')).json();expect(after.map(j=>j.id)).toEqual(before.map(j=>j.id));
  await page.screenshot({path:out+'/desktop.png',fullPage:true});await page.setViewportSize({width:390,height:844});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);await page.screenshot({path:out+'/mobile.png',fullPage:true});expect(errors).toEqual([]);
  await page.locator('.nav[data-view=new]').click();await page.locator('#environment-reuse').selectOption('off');await expect(page.locator('#environment-reuse')).toHaveValue('off');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await fs.writeFile(out+'/acceptance.json',JSON.stringify({status:'passed',version:c.version,images:9,scanpy_images:4,recorded_compatible_scanpy_191:2,checks:['actual indexed version receipts','conflicting 1.9.6 rejected','partial inventory disclosed','no model/analysis job created','390px without overflow','reuse default and user override'],page_errors:errors,live_container_reuse:'not_run; Docker host blocked'},null,2));
  console.log(JSON.stringify({status:'passed',images:9,candidates:2}));
 }finally{await browser.close();}
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});

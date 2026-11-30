// Actual imported development records, authenticated production UI; no analysis submitted.
const {chromium,expect}=require('@playwright/test');
const fs=require('node:fs/promises'),os=require('node:os'),path=require('node:path');
async function main(){
 const out=process.env.BIOPACK_UI_OUTPUT||'E:/paper2container/artifacts/contract-planning-ui';await fs.mkdir(out,{recursive:true});
 const imported=JSON.parse(await fs.readFile('D:/BioPack/contract-planning-20261124/trial-2/workbench-import.json','utf8'));
 const c=JSON.parse(await fs.readFile(path.join(os.homedir(),'.biopack/connection.json'),'utf8'));
 const browser=await chromium.launch({headless:true});const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(t=>sessionStorage.setItem('biopack-token',t),c.token);
 try{
  await page.goto(c.url+'/#view=jobs');await expect(page.locator('#connection-status')).toHaveText('本地服务已连接');
  const before=await(await page.request.get(c.url+'/api/jobs')).json();
  await page.locator('[data-job="'+imported.job_id+'"]').click();await page.locator('[data-job-tab=sources]').click();
  const panel=page.locator('#job-contract-evidence');await expect(panel).toContainText('映射检查通过');
  await panel.locator('.diagnostic-panel>details>summary').first().click();
  await expect(panel).toContainText('实际输入：通过');await expect(panel).toContainText('构建与执行：阻塞');await expect(panel).toContainText('原方法一致性：未执行');
  await panel.locator('.relationship-query').first().click();
  await expect(panel.locator('.relationship-results').first()).toContainText('提议匹配');
  await expect(panel.locator('.relationship-results').first()).toContainText('不代表科学验证通过');
  await page.locator('#evidence-query').fill('counts');await page.locator('#evidence-source').fill('analysis_paper_kb_7ad2d9cee5');
  await page.locator('#evidence-revision').fill('not-the-captured-version');await page.locator('#evidence-search button').click();
  await expect(page.locator('#evidence-results')).toContainText('没有自动改用其他版本');
  await page.locator('#evidence-revision').fill('2e98705347ea484c36caa9ba10de1987b09081bf');await page.locator('#evidence-search button').click();
  await expect(page.locator('#evidence-results>details').first()).toBeVisible();
  await page.locator('#evidence-results>details>summary').first().click();await expect(page.locator('#evidence-results')).toContainText('固定快照');
  await page.screenshot({path:out+'/desktop.png',fullPage:true});await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:out+'/mobile.png',fullPage:true});
  const overflow=await page.evaluate(()=>({width:innerWidth,scrollWidth:document.documentElement.scrollWidth,elements:[...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(-20).map(e=>({tag:e.tagName,id:e.id,class:e.className,width:e.getBoundingClientRect().width,right:e.getBoundingClientRect().right}))}));
  await fs.writeFile(out+'/layout-check.json',JSON.stringify(overflow,null,2));expect(overflow.scrollWidth<=overflow.width).toBe(true);
  const after=await(await page.request.get(c.url+'/api/jobs')).json();expect(after.map(j=>j.id)).toEqual(before.map(j=>j.id));expect(errors).toEqual([]);
  await fs.writeFile(out+'/acceptance.json',JSON.stringify({status:'passed',version:c.version,job_id:imported.job_id,checks:['grounded mapping distinct from input checks','actual input passed / containers blocked / fidelity not run','wrong version returns no fallback','correct commit and exact source excerpts','390px without overflow','read-only queries create no jobs'],page_errors:errors},null,2));
  console.log(JSON.stringify({status:'passed',version:c.version,job_id:imported.job_id}));
 }finally{await browser.close();}
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});

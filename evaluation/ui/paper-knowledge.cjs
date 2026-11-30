const {chromium,expect}=require('@playwright/test');
const fs=require('node:fs/promises');
async function main(){
 const out='D:/BioPack/paper-knowledge-20261124/ui';await fs.mkdir(out,{recursive:true});
 const browser=await chromium.launch({headless:true}),page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>sessionStorage.setItem('biopack-token','paper-knowledge-ui-test-only'));
 try{
  await page.goto('http://127.0.0.1:8768/#view=jobs');await expect(page.locator('#connection-status')).toHaveText('本地服务已连接');
  await expect(page.locator('[data-job]')).toHaveCount(2);const records=await(await page.request.get('http://127.0.0.1:8768/api/jobs')).json();const checked=[];
  for(const job of records){
   await page.locator(`[data-job="${job.id}"]`).click();await page.locator('[data-job-tab=sources]').click();
   const response=await(await page.request.get('http://127.0.0.1:8768/api/jobs/'+job.id)).json();const scanpy=response.method_knowledge[0].methods.find(m=>m.method_name==='Scanpy');
   await expect(page.locator('#job-knowledge')).toContainText(scanpy.paper_versions[0]);await expect(page.locator('#job-knowledge')).toContainText('1.13.0');await expect(page.locator('#job-knowledge')).toContainText(scanpy.resolved_commit.slice(0,12));
   const files=await(await page.request.get('http://127.0.0.1:8768/api/artifacts?owner='+job.id)).json();expect(files.some(f=>f.name.endsWith('method-knowledge.json'))).toBe(true);
   checked.push({paper:response.method_knowledge[0].paper_source_id,version:scanpy.paper_versions[0],artifact_download_listed:true});
  }
  await page.screenshot({path:out+'/desktop.png',fullPage:true});await page.setViewportSize({width:390,height:844});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);await page.screenshot({path:out+'/mobile.png',fullPage:true});expect(errors).toEqual([]);
  await fs.writeFile(out+'/acceptance.json',JSON.stringify({status:'passed',checked,page_errors:errors,mobile_width:390,scope:'Real extraction records in isolated read-only UI fixture; no model or container success implied'},null,2));console.log(JSON.stringify({status:'passed',checked}));
 }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});

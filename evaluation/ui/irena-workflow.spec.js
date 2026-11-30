const {test,expect}=require('@playwright/test');
const fs=require('node:fs/promises');
const path=require('node:path');
const os=require('node:os');
const ROOT=path.resolve(__dirname,'../..');

test('delivered RNA workflow runs from the browser with all five checked nodes',async({page})=>{
  test.setTimeout(600000);
  const connection=JSON.parse(await fs.readFile(path.join(os.homedir(),'.biopack/connection.json'),'utf8'));
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(token=>sessionStorage.setItem('biopack-token',token),connection.token);
  await page.goto('/');
  await expect(page.locator('#connection-status')).toHaveText('本地服务已连接');
  await page.locator('.nav[data-view=library]').click();
  const card=page.locator('.workflow-card').filter({hasText:'IReNA'});
  await expect(card).toContainText('chr20');
  await expect(page.locator('[data-run^="irena-"]')).toHaveCount(5);
  const submission=page.waitForResponse(r=>r.url().endsWith('/api/jobs')&&r.request().method()==='POST');
  await card.locator('[data-workflow]').click();
  const job=await(await submission).json();
  await fs.writeFile(path.join(ROOT,'artifacts/irena-web-workflow-job.json'),JSON.stringify({job_id:job.id}));
  await expect(page.locator('#job-detail .detail-heading .badge')).toHaveText('通过',{timeout:540000});
  await expect(page.locator('#job-artifacts')).toContainText('workflow.json');
  const response=await page.request.get('/api/jobs/'+job.id,{headers:{Authorization:'Bearer '+connection.token}});
  const completed=await response.json();
  expect(Object.values(completed.summary.nodes).map(n=>n.status)).toEqual(Array(5).fill('passed'));
  expect(errors).toEqual([]);
  await page.screenshot({path:path.join(ROOT,'artifacts/irena-web-workflow-passed.png'),fullPage:true});
});

const {test,expect}=require('@playwright/test');
const fs=require('node:fs/promises');
const path=require('node:path');
const os=require('node:os');
const ROOT=path.resolve(__dirname,'../..');

test('blocked paper job explains cause and preserves sources on revision without submitting',async({page})=>{
  const c=JSON.parse(await fs.readFile(path.join(os.homedir(),'.biopack/connection.json'),'utf8'));
  const record=JSON.parse(await fs.readFile(path.join(ROOT,'artifacts/irena-recovery-job.json'),'utf8'));
  const errors=[],submissions=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(r.method()==='POST'&&new URL(r.url()).pathname==='/api/jobs')submissions.push(r.url());});
  await page.addInitScript(token=>sessionStorage.setItem('biopack-token',token),c.token);
  await page.goto('/');
  await expect(page.locator('#connection-status')).toHaveText('本地服务已连接');
  await page.locator('.nav[data-view=jobs]').click();
  await page.locator(`[data-job="${record.original_job_id}"]`).click();
  await expect(page.locator('#job-detail .detail-heading .badge')).toHaveText('阻塞');
  await expect(page.locator('.diagnostic-panel')).toContainText('尚未获取论文对应代码');
  await expect(page.locator('#revise-job')).toBeVisible();
  await page.screenshot({path:path.join(ROOT,'artifacts/irena-blocker-diagnostics.png'),fullPage:true});
  await page.locator('#revise-job').click();
  await expect(page.locator('#goal')).toHaveValue('我想使用完整的这个方法');
  await expect(page.locator('#paper-list')).toContainText('main.pdf');
  await expect(page.locator('#mode')).toHaveValue('package');
  await expect(page.locator('#notice')).toContainText('已保留原来的论文和输入');
  await page.screenshot({path:path.join(ROOT,'artifacts/irena-retry-preserved.png'),fullPage:true});
  expect(submissions).toEqual([]);
  expect(errors).toEqual([]);
});

test('completed recovery shows real code discovery and partial scope',async({page})=>{
  const c=JSON.parse(await fs.readFile(path.join(os.homedir(),'.biopack/connection.json'),'utf8'));
  const record=JSON.parse(await fs.readFile(path.join(ROOT,'artifacts/irena-recovery-job.json'),'utf8'));
  await page.addInitScript(token=>sessionStorage.setItem('biopack-token',token),c.token);
  await page.goto('/');
  await expect(page.locator('#connection-status')).toHaveText('本地服务已连接');
  await page.locator('.nav[data-view=jobs]').click();
  await page.locator(`[data-job="${record.recovery_job_id}"]`).click();
  await expect(page.locator('#job-detail .detail-heading .badge')).toHaveText('部分通过');
  await expect(page.locator('.diagnostic-panel')).toContainText('单个步骤通过不代表完整方法已完成');
  await expect(page.locator('.diagnostic-panel')).not.toContainText('尚未获取论文对应代码');
  await expect(page.locator('.diagnostic-panel')).toContainText('https://github.com/jiang-junyao/IReNA');
  await expect(page.locator('#job-artifacts')).toContainText('diagnostics.json');
  await page.screenshot({path:path.join(ROOT,'artifacts/irena-recovery-classified.png'),fullPage:true});
});

const {test,expect}=require('@playwright/test');
const fs=require('node:fs/promises');
const path=require('node:path');
const os=require('node:os');
const ROOT=path.resolve(__dirname,'../..');
async function login(page){const c=JSON.parse(await fs.readFile(path.join(os.homedir(),'.biopack/connection.json'),'utf8'));await page.addInitScript(token=>sessionStorage.setItem('biopack-token',token),c.token);
  await page.goto('/');await expect(page.locator('#connection-status')).toHaveText('本地服务已连接');}
test('desktop navigation, real queued Docker execution and scoped download',async({page})=>{
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await login(page);
  await page.screenshot({path:path.join(ROOT,'artifacts/console-desktop.png'),fullPage:true,animations:'disabled'});
  await page.getByRole('button',{name:'ATAC 降维',exact:true}).click();await expect(page.locator('#goal')).toContainText(/.*/);expect(await page.locator('#goal').inputValue()).toContain('scATAC');
  await page.locator('.nav[data-view=catalog]').click();await page.locator('#catalog-search').fill('cell_annotation');await expect(page.locator('#catalog-table tr')).not.toHaveCount(0);await page.locator('[data-contract]').first().click();await expect(page.locator('#spec-dialog')).toBeVisible();await page.locator('#spec-dialog .dialog-close').click();
  await page.locator('.nav[data-view=library]').click();await expect(page.locator('[data-run=pca_atac_tfidf_embedding]')).toBeVisible();await page.locator('[data-run=pca_atac_tfidf_embedding]').click();await page.locator('#run-form [type=submit]').click();
  await expect(page.locator('#job-detail .detail-heading .badge')).toHaveText('通过',{timeout:150000});
  await expect(page.locator('#job-artifacts')).toContainText('result.json');
  await page.screenshot({path:path.join(ROOT,'artifacts/console-job.png'),fullPage:true,animations:'disabled'});
  const downloadPromise=page.waitForEvent('download');await page.locator('[data-download="output/result.json"]').click();const download=await downloadPromise;const filename=await download.path();const result=JSON.parse(await fs.readFile(filename,'utf8'));expect(result.status).toBe('passed');expect(result.tool).toBe('pca_atac_tfidf_embedding');
  expect(errors).toEqual([]);
});
test('mobile reflow and missing-source validation',async({page})=>{
  await page.setViewportSize({width:390,height:844});await login(page);await page.locator('#goal').fill('只提供目标，尚未提供任何来源');await page.locator('#submit-job').click();await expect(page.locator('#notice')).toContainText('at least one PDF or GitHub');
  const width=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,width:innerWidth}));expect(width.scroll).toBeLessThanOrEqual(width.width);
  await page.screenshot({path:path.join(ROOT,'artifacts/console-mobile.png'),fullPage:true});
});

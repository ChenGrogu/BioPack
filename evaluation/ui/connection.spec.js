const {test,expect}=require('@playwright/test');
const path=require('node:path');
const os=require('node:os');

test('file login persists across tabs without retaining the API token in web storage',async({page,context})=>{
  await page.goto('/');
  await expect(page.locator('#auth-dialog')).toBeVisible();
  await page.locator('#connection-file').setInputFiles(path.join(os.homedir(),'.biopack/connection.json'));
  await expect(page.locator('#connection-status')).toHaveText('本地服务已连接');
  await expect(page.locator('#auth-dialog')).not.toBeVisible();
  expect(await page.evaluate(()=>sessionStorage.getItem('biopack-token'))).toBeNull();
  expect(await page.evaluate(()=>document.cookie)).not.toContain('biopack_browser_session');
  const second=await context.newPage();await second.goto('/');
  await expect(second.locator('#connection-status')).toHaveText('本地服务已连接');
  await expect(second.locator('#auth-dialog')).not.toBeVisible();
  await second.reload();await expect(second.locator('#connection-status')).toHaveText('本地服务已连接');
  await second.locator('.nav[data-view=library]').click();
  await expect(second.locator('.workflow-card')).toContainText('IReNA');
  await second.screenshot({path:path.resolve(__dirname,'../../artifacts/connection-recovery.png'),fullPage:true});
});

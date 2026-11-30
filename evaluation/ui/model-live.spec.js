const {test,expect}=require('@playwright/test');
const fs=require('node:fs/promises');
const os=require('node:os');
const path=require('node:path');
test('live console exposes model settings without changing the active provider',async({page})=>{
  const c=JSON.parse(await fs.readFile(path.join(os.homedir(),'.biopack/connection.json'),'utf8'));
  await page.addInitScript(token=>sessionStorage.setItem('biopack-token',token),c.token);
  await page.goto('/#model');
  await expect(page.locator('#view-model')).toBeVisible();
  await expect(page.locator('#llm-provider')).toHaveValue('codex');
  await page.locator('#llm-provider').selectOption('openai_compatible');
  await page.locator('#llm-preset').selectOption('deepseek');
  await expect(page.locator('#llm-base-url')).toHaveValue('https://api.deepseek.com');
  await expect(page.locator('#llm-key')).toHaveValue('');
  await expect(page.locator('#test-model')).toBeVisible();
  await page.screenshot({path:path.resolve(__dirname,'../../artifacts/model-api-live.png'),fullPage:true});
  const response=await page.request.get('/api/model-settings',{headers:{Authorization:'Bearer '+c.token}});
  expect((await response.json()).provider).toBe('codex');
});

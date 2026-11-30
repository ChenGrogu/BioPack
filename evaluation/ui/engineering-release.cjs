// Actual installed-wheel browser checks. No model or container success is mocked.
const {chromium}=require('playwright');
const {expect}=require('@playwright/test');
const fs=require('node:fs/promises');
const path=require('node:path');
(async()=>{
 const root=process.env.BIOPACK_RELEASE_DIR||'D:/BioPack/engineering-release-20261124';
 const connection=JSON.parse(await fs.readFile(path.join(root,'wheel-connection.json'),'utf8'));
 const browser=await chromium.launch();const page=await browser.newPage({viewport:{width:1440,height:1000}});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 try{
  await page.goto(connection.url);await page.locator('#connection-file').setInputFiles(path.join(root,'wheel-connection.json'));
  await expect(page.locator('#connection-status')).toHaveText('本地服务已连接',{timeout:45000});
  const views=['new','jobs','library','advisor','data','catalog','model','connect'];
  for(const view of views){await page.locator('.nav[data-view='+view+']').click();await page.waitForTimeout(300);}
  await page.locator('.nav[data-view=catalog]').click();await page.locator('#catalog-search').fill('cell_qc');
  await expect(page.locator('[data-contract]').first()).toBeVisible();
  await page.locator('[data-contract]').first().click();await expect(page.locator('#spec-dialog')).toBeVisible();
  await page.locator('#spec-dialog .dialog-close').click();
  await page.screenshot({path:path.join(root,'installed-web-desktop.png'),fullPage:true});
  await page.setViewportSize({width:390,height:844});
  const widths=[];
  for(const view of views){
   await page.locator('.nav[data-view='+view+']').click();await page.waitForTimeout(250);
   const size=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,width:innerWidth}));
   expect(size.scroll).toBeLessThanOrEqual(size.width);widths.push({view,...size});
  }
  await page.screenshot({path:path.join(root,'installed-web-mobile.png'),fullPage:true});
  expect(errors).toEqual([]);
  await fs.writeFile(path.join(root,'browser-install-check.json'),JSON.stringify({status:'passed',views,widths,js_errors:errors,scope:'Installed wheel: authentication, navigation, catalog detail, mobile layout; analysis verified separately'},null,2));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});

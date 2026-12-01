// Real-browser checks of the merged console. No fake API or scientific outputs.
const {chromium,expect}=require('@playwright/test');
const fs=require('node:fs'),path=require('node:path');
const [connectionFile,output,input]=process.argv.slice(2);
const connection=JSON.parse(fs.readFileSync(connectionFile,'utf8'));
fs.mkdirSync(output,{recursive:true});
const safe=value=>String(value).replaceAll(connection.token,'[REDACTED]');
(async()=>{
 const browser=await chromium.launch(),context=await browser.newContext({viewport:{width:1500,height:1000}}),page=await context.newPage();
 const report={started:new Date().toISOString(),status:'running',scope:'Merged UI and existing local data/advisor services; not scientific benchmarking',checks:[],errors:[]};
 page.on('pageerror',error=>report.errors.push(safe(error.message)));
 const api=async(endpoint)=>{const r=await context.request.get(connection.url+endpoint);if(!r.ok())throw Error(endpoint+' '+r.status());return r.json()};
 const logo=async()=>{await expect(page.locator('img.brand-logo')).toBeVisible();await page.waitForFunction(()=>{const e=document.querySelector('img.brand-logo');return e.complete&&e.naturalWidth>0});};
 try{
  await expect.poll(async()=>{try{return (await context.request.get(connection.url+'/')).status()}catch{return 0}},{timeout:45000}).toBe(200);
  const auth=await context.request.post(connection.url+'/api/session',{headers:{Authorization:'Bearer '+connection.token}});expect(auth.ok()).toBe(true);
  for(const view of ['new','jobs','library','data','advisor','catalog','model','connect']){
   await page.goto(connection.url+'/#'+view);await expect(page.locator('#connection-status')).toHaveText('本地服务已连接',{timeout:45000});
   await expect(page.locator('#view-'+view)).toBeVisible();await logo();await expect(page.locator('#console-version')).toContainText('0.8.5.dev5');
   report.checks.push({view,status:'passed'});
   if(['new','library','connect'].includes(view))await page.screenshot({path:path.join(output,'console-'+view+'.png'),fullPage:false});
  }
  await page.goto(connection.url+'/#data');await expect(page.locator('#view-data')).toBeVisible();
  await page.locator('#prepare-files').setInputFiles(path.join(input,'matrix.h5ad'));
  await expect(page.locator('.data-dataset')).toHaveCount(1);await page.locator('.data-layer').selectOption('counts');
  await page.locator('#prepare-goal').fill('GSE290979 完整培养数据：检查原始 bulk RNA 计数并匹配已有方法');
  await page.locator('#prepare-data').click();await expect(page.locator('#data-results')).toContainText('数据已转换',{timeout:45000});
  const preparations=await api('/api/data/preparations');report.data_preparation=preparations[0];
  await page.screenshot({path:path.join(output,'console-data.png'),fullPage:false});
  await page.locator('.nav[data-view=advisor]').click();await expect(page.locator('#advisor-mode')).toBeVisible();
  await page.locator('#advisor-mode').selectOption('local');await page.locator('#advisor-domain').selectOption('bulk_rna');
  await page.locator('#advisor-scale').selectOption('raw_counts');await page.locator('#advisor-device').selectOption('cpu');await page.locator('#advisor-offline').selectOption('yes');
  await page.locator('#advisor-message').fill('我有 bulk RNA 原始 counts，每组有独立生物学重复，Linux CPU 离线分析，比较处理组和对照组。请比较 DESeq2 和 edgeR。');
  await page.locator('#advisor-send').click();await expect(page.locator('.advisor-method').first()).toBeVisible({timeout:45000});
  await expect(page.locator('#advisor-results')).toContainText('edgeR');await expect(page.locator('#advisor-send')).toBeEnabled();
  await page.reload();await expect(page.locator('#advisor-transcript .user')).toHaveCount(1);await expect(page.locator('#advisor-mode')).toHaveValue('local');
  report.checks.push({action:'local_advisor_and_reload',status:'passed',model_call:false});
  await page.screenshot({path:path.join(output,'console-advisor.png'),fullPage:false});
  const jobsBefore=(await api('/api/jobs')).map(x=>x.id).sort();
  await page.locator('[data-advisor-handoff]').first().click();await expect(page.locator('#view-new')).toBeVisible();
  expect((await api('/api/jobs')).map(x=>x.id).sort()).toEqual(jobsBefore);
  report.checks.push({action:'advisor_handoff_without_build_submission',status:'passed'});
  await page.locator('a[href="/workbench.html"]').click();await expect(page.locator('#workspace')).toBeVisible();await logo();
  await page.locator('.feature-menu summary').click();await page.locator('.feature-links a[href="/#data"]').click();await expect(page.locator('#view-data')).toBeVisible();
  await page.locator('a[href="/workbench.html"]').click();await expect(page.locator('#workspace')).toBeVisible();
  await page.setViewportSize({width:390,height:844});await logo();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.screenshot({path:path.join(output,'workbench-mobile.png'),fullPage:true});
  report.checks.push({action:'official_logo_old_new_navigation_mobile',status:'passed'});
  expect(report.errors).toEqual([]);report.status='passed';
 }catch(e){report.status='failed';report.errors.push(safe(e.stack));await page.screenshot({path:path.join(output,'failure.png'),fullPage:true}).catch(()=>{});}
 finally{report.finished=new Date().toISOString();fs.writeFileSync(path.join(output,'report.json'),JSON.stringify(report,null,2));await browser.close();console.log(JSON.stringify({status:report.status,checks:report.checks,errors:report.errors}));if(report.status!=='passed')process.exitCode=1;}
})();

// Read-only production workbench check; no jobs, settings or scientific results are changed.
const {chromium}=require('playwright');
const {expect}=require('@playwright/test');
const fs=require('node:fs/promises');
const path=require('node:path');
(async()=>{
 const output=process.env.BIOPACK_WEB_CHECK_OUTPUT;
 const connectionPath=process.env.BIOPACK_WEB_CONNECTION;
 if(!output||!connectionPath)throw Error('Explicit output and connection file required');
 const connection=JSON.parse(await fs.readFile(connectionPath,'utf8'));
 const browser=await chromium.launch();const page=await browser.newPage({viewport:{width:1440,height:1000}});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const report={status:'running',scientific_analyses:0,settings_changed:false,job_submissions:0};
 try{
  await page.goto(connection.url);await page.locator('#connection-file').setInputFiles(connectionPath);
  await expect(page.locator('#connection-status')).toHaveText('本地服务已连接',{timeout:45000});
  const headers={Authorization:'Bearer '+connection.token};
  const get=async route=>{const r=await fetch(connection.url+route,{headers});if(!r.ok)throw Error('API status '+r.status);return r.json()};
  const bundles=await get('/api/bundles'),methods=await get('/api/methods');
  const required=['scmap-reference','singler-reference','pydeseq2-rna-design','edger-rna-design','signac-lsi-binary','snapatac2-spectral-binary','featurecounts-atac-paired','pydeseq2-atac-biological','edger-atac-biological'];
  const selected=required.map(tool=>bundles.find(b=>b.tool_id===tool&&b.data_kind==='complete_public_inputs'));
  expect(selected.every(Boolean)).toBeTruthy();
  for(const row of selected){
   expect(row.validation.docker).toBe('passed');
   expect(row.validation.singularity).toBe('passed');
   expect(JSON.stringify(row.validation_scope)).toMatch(/helper/);
   if(row.tool_id!=='featurecounts-atac-paired'){
    expect(row.example_available).toBeTruthy();expect(row.example_source).toBe('bundle_validation');
   }
  }
  const edger=methods.filter(m=>m.capabilities.some(c=>c.tool_id==='edger-rna-design'||c.tool_id==='edger-atac-biological'));
  expect(edger.length).toBe(1);
  await page.locator('.nav[data-view=library]').click();
  const card=page.locator('[data-method-card="'+edger[0].method_id+'"]');
  await expect(card).toBeVisible();await card.scrollIntoViewIfNeeded();
  await page.screenshot({path:path.join(output,'library-desktop.png'),fullPage:true});
  const widths=[];
  for(const size of [{width:1440,height:1000},{width:390,height:844}]){
   await page.setViewportSize(size);
   for(const view of ['new','jobs','library','advisor','data','catalog','model','connect']){
    await page.locator('.nav[data-view='+view+']').click();await page.waitForTimeout(100);
    const w=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,width:innerWidth}));
    expect(w.scroll).toBeLessThanOrEqual(w.width);widths.push({view,...w});
   }
  }
  await page.locator('.nav[data-view=library]').click();
  await page.screenshot({path:path.join(output,'library-mobile.png'),fullPage:true});
  expect(errors).toEqual([]);
  Object.assign(report,{status:'passed',required_usages:required,accepted_full_input_examples:8,edger_method_cards:1,widths,js_errors:errors,scope:'Authentication, library evidence, preserved method grouping and desktop/mobile navigation; no new scientific runs'});
 }catch(error){report.status='failed';report.error=String(error);process.exitCode=1;}
 finally{await fs.writeFile(path.join(output,'browser-report.json'),JSON.stringify(report,null,2));await browser.close();}
})().catch(error=>{console.error(error);process.exit(1)});

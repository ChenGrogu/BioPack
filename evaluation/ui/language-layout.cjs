// Real browser checks: translation must preserve structure, controls and geometry.
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve(process.argv[2]),out=path.join(root,process.argv[3]);fs.mkdirSync(out);
const connection=JSON.parse(fs.readFileSync(path.join(root,'connection.json'),'utf8'));
const report={status:'running',scope:'Language layout only; no model or scientific execution',checks:[],pages:[],errors:[]};
const verify=(condition,label)=>{report.checks.push({label,passed:!!condition});};
(async()=>{
 const browser=await chromium.launch({headless:true}),context=await browser.newContext({viewport:{width:1440,height:1000}}),page=await context.newPage();
 page.on('pageerror',e=>report.errors.push(e.message));
 try{
  await context.request.post(connection.url+'/api/session',{headers:{Authorization:'Bearer '+connection.token}});
  for(const width of [1440,1024,390]){
   await page.setViewportSize({width,height:1000});
   for(const view of ['new','jobs','library','data','advisor','catalog','model','connect','workbench','knowledge','benchmark']){
    const route=view==='workbench'?'/workbench.html':['knowledge','benchmark'].includes(view)?'/preparation.html#'+view:'/#'+view;
    await page.goto(connection.url+route);await page.locator('[data-locale=en]').waitFor();
    if(view==='library')await page.locator('.method-card').first().waitFor();
    if(view==='knowledge')await page.waitForFunction(()=>document.querySelector('#index-status').textContent.includes('464'));
    if(view==='benchmark'){
     await page.locator('#existing-benchmark summary').click();
     await page.locator('[data-preparation]').first().waitFor();await page.locator('[data-preparation]').first().click();await page.locator('.prep-receipt').waitFor();
    }
    for(const locale of ['en','zh-CN','en']){
     await page.locator('[data-locale="'+locale+'"]').click();await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
     const state=await page.evaluate(()=>{
      const visible=e=>!!(e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden');
      const labels=[...document.querySelectorAll('.sidebar .nav')].filter(visible).map(e=>({text:e.innerText.trim(),width:e.getBoundingClientRect().width,height:e.getBoundingClientRect().height}));
      const overflow=[...document.querySelectorAll('main,header,.panel-heading,.primary,.secondary,.prep-receipt,.nav,.usage-panel,.language-switch')].filter(visible).filter(e=>e.scrollWidth>e.clientWidth+3&&getComputedStyle(e).overflowX==='visible').map(e=>({tag:e.tagName,cls:e.className,text:e.innerText.slice(0,80),width:e.clientWidth,content:e.scrollWidth}));
      const decorative=[...document.querySelectorAll('.target-row span')].filter(visible).map(e=>({text:e.innerText,padding:getComputedStyle(e).padding,border:getComputedStyle(e).borderWidth}));
      return {lang:document.documentElement.lang,scrollWidth:document.documentElement.scrollWidth,viewport:innerWidth,labels,overflow,decorative,
        controls:document.querySelectorAll('input,select,textarea,button').length,
        invalidOption:!!document.querySelector('option [data-i18n]'),destructiveBindings:[...document.querySelectorAll('[data-i18n]')].filter(e=>e.querySelector('input,select,textarea,button')).map(e=>e.outerHTML.slice(0,150))};
     });
     report.pages.push({width,view,locale,...state});
     verify(state.scrollWidth<=width+1,`${width}/${view}/${locale}: no page overflow`);
     verify(state.labels.every(l=>l.text.length>0),`${width}/${view}/${locale}: navigation labels visible`);
     verify(!state.invalidOption&&state.destructiveBindings.length===0,`${width}/${view}/${locale}: translation keeps valid controls`);
     if(width===1440&&['new','workbench','benchmark'].includes(view)&&locale==='zh-CN')await page.screenshot({path:path.join(out,view+'-zh.png'),fullPage:false});
     if(width===390&&view==='new'&&locale==='en')await page.screenshot({path:path.join(out,'mobile-en.png'),fullPage:false});
    }
   }
  }
  verify(report.errors.length===0,'no browser JavaScript errors');report.status=report.checks.every(x=>x.passed)?'passed':'failed';
 }catch(e){report.status='failed';report.errors.push(String(e.stack).replaceAll(connection.token,'[REDACTED]'));await page.screenshot({path:path.join(out,'failure.png')}).catch(()=>{});}
 finally{fs.writeFileSync(path.join(out,'report.json'),JSON.stringify(report,null,2));await browser.close();console.log(JSON.stringify({status:report.status,checks:report.checks.length,failures:report.checks.filter(x=>!x.passed).slice(0,20),errors:report.errors}));if(report.status!=='passed')process.exitCode=1;}
})();

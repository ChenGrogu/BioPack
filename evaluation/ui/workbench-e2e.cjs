// Real local service + real, previously deposited bulk RNA input; no mocked API.
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const connection=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const output=path.resolve(process.argv[3]);fs.mkdirSync(output,{recursive:true});
const safe=value=>String(value).replaceAll(connection.token,'[REDACTED]');
const bundle=process.argv[4],input=path.join(bundle,'examples/full-input');
const report={started:new Date().toISOString(),scope:'Workbench development; excluded from GPB performance denominator',steps:[],errors:[]};
const delay=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{const browser=await chromium.launch();const context=await browser.newContext({viewport:{width:1550,height:1050}});let page=await context.newPage();page.on('pageerror',e=>report.errors.push(safe(e.message)));
const api=async(method,endpoint,body)=>{const r=await context.request.fetch(connection.url+endpoint,{method,data:body,headers:{Authorization:'Bearer '+connection.token}});if(!r.ok())throw Error(endpoint+' '+r.status()+' '+await r.text());return r.json()};
try{
 await api('POST','/api/session');await page.goto(connection.url+'/workbench.html');await page.locator('#workspace').waitFor({state:'visible'});
 await page.locator('#new-project').click();await page.locator('#create-name').fill('论文方法复用 · bulk RNA');await page.locator('#create-form button[type=submit],#create-form button:not([type])').last().click();
 await page.locator('#create-dialog').waitFor({state:'hidden'});await page.waitForFunction(()=>document.querySelector('#session').value.length===32);let project=await page.locator('#project').inputValue();let session=await page.locator('#session').inputValue();report.project_id=project;report.session_id=session;
 async function upload(kind,file,title){await page.locator('#material-kind').selectOption(kind);await page.locator('#material-title').fill(title);await page.locator('#material-file').setInputFiles(file);await page.locator('#material-title').fill(title);await page.locator('#material-form button').click();await page.locator('#records').getByText(title,{exact:true}).waitFor();report.steps.push({action:'import',kind,title});}
 await upload('paper','D:/BioPack/paper-knowledge-20261124/papers/wet_dry.pdf','原论文 PDF · 方法版本依据');
 await upload('request',path.join(input,'request.json'),'完整培养数据 · 标准请求');
 await upload('input',path.join(input,'matrix.h5ad'),'GSE290979 · 原始计数');
 await page.locator('#method-query').fill(process.argv[5]||'edger');await page.locator('#search-form button').click();await page.getByRole('button',{name:'固定此版本',exact:true}).first().click();await page.waitForFunction(()=>document.querySelector('#selected-method').textContent.includes('blocked_bulk_lrt'));
 report.steps.push({action:'pin_method',bundle});
 await page.locator('#check-inputs').click();await page.waitForFunction(()=>document.querySelector('#jobs').textContent.includes('input_check'));
 async function waitTool(tool,limit=180000){const start=Date.now();while(Date.now()-start<limit){const calls=await api('GET',`/api/projects/${project}/calls?session=${session}`);const c=calls.find(c=>c.tool===tool);if(c&&c.job&&!['preparing','queued','running','cancelling'].includes(c.job.status)){report.steps.push({action:tool,call_id:c.id,job_id:c.job_id,status:c.job.status,result:c.result});return c}await delay(1500)}throw Error(tool+' timed out');}
 const checked=await waitTool('input_check');if(checked.job.status!=='passed')throw Error('Input checks failed: '+JSON.stringify(checked.result));
 await page.locator('#run-method').click();await page.waitForFunction(()=>document.querySelector('#jobs').textContent.includes('method_run'));
 const before=await api('GET',`/api/projects/${project}/calls?session=${session}`);await page.close();page=await context.newPage();await page.goto(connection.url+'/workbench.html');await page.locator('#workspace').waitFor({state:'visible'});await delay(1200);
 const after=await api('GET',`/api/projects/${project}/calls?session=${session}`);report.steps.push({action:'close_and_reconnect',same_call_ids:JSON.stringify(before.map(c=>c.id).sort())===JSON.stringify(after.map(c=>c.id).sort())});
 const run=await waitTool('method_run',210000);if(run.job.status!=='passed')throw Error('Container analysis failed: '+JSON.stringify(run.result));await page.locator('#jobs .job').filter({hasText:'method_run'}).first().click();await delay(600);
 await page.getByRole('button',{name:'查看并导出结果'}).click();await page.locator('#downloads .file').first().waitFor();
 const downloadPromise=page.waitForEvent('download');await page.locator('#downloads .file').filter({hasText:'completion.json'}).getByRole('button',{name:'下载'}).click();const download=await downloadPromise;await download.saveAs(path.join(output,'downloaded-completion.json'));report.steps.push({action:'export_actual_completion',status:'passed'});
 await page.getByRole('button',{name:'保存经验依据'}).click();await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('已保存实际尝试'));
 await page.screenshot({path:path.join(output,'workbench-desktop.png'),fullPage:true});await page.setViewportSize({width:390,height:844});await page.screenshot({path:path.join(output,'workbench-mobile.png'),fullPage:true});
 report.ui_status='passed';report.analysis_status=run.job.status;
}catch(e){report.ui_status='failed';report.errors.push(safe(e.stack));await page.screenshot({path:path.join(output,'failure.png'),fullPage:true}).catch(()=>{});}
finally{report.finished=new Date().toISOString();fs.writeFileSync(path.join(output,'report.json'),JSON.stringify(report,null,2));await browser.close();console.log(JSON.stringify({ui_status:report.ui_status,analysis_status:report.analysis_status,steps:report.steps.map(s=>({action:s.action,status:s.status})),errors:report.errors}));if(report.ui_status!=='passed')process.exitCode=1;}
})();


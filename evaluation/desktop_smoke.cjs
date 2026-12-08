// Packaged-app checks. This exercises the controller, not scientific fidelity.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {_electron}=require(process.env.BIOPACK_PLAYWRIGHT||'playwright');
const exe=path.resolve(process.argv[2]),out=path.resolve(process.argv[3]),data=path.join(out,'workspace');
fs.mkdirSync(out,{recursive:true});const checks=[];
let desktop,page;
const record=(name,details={})=>{checks.push({name,status:'passed',...details});fs.writeFileSync(path.join(out,'checks.json'),JSON.stringify(checks,null,2))};
const env={...process.env,PATH:process.env.SystemRoot+'\\System32',BIOPACK_CONNECTION_FILE:''};
async function launch(){
 desktop=await _electron.launch({executablePath:exe,args:['--data-dir',data],env,timeout:120000});
 page=await desktop.firstWindow({timeout:120000});
 await page.locator('#new-project').waitFor({state:'visible',timeout:90000});
}
async function closeClient(){
 const closed=page.waitForEvent('close',{timeout:15000});
 await desktop.evaluate(({BrowserWindow})=>{for(const win of BrowserWindow.getAllWindows())win.close()}).catch(()=>{});
 await closed;
 // Electron 45's Node inspector can keep the instrumented main process alive.
 // Native Alt+F4 is verified separately; terminate only this debug process.
 const child=desktop.process();if(child.exitCode===null){child.kill();await new Promise(resolve=>child.once('exit',resolve))}
}
async function api(route,body){const c=JSON.parse(fs.readFileSync(path.join(data,'connection.json')));const r=await fetch(c.url+route,{method:body?'POST':'GET',headers:{Authorization:'Bearer '+c.token,'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});return {status:r.status,value:await r.json()}}
(async()=>{
 await launch();
 record('packaged_start_without_system_python_node_or_git',{version:await desktop.evaluate(({app})=>app.getVersion())});
 const before=(await api('/api/desktop/status')).value;
 assert.equal(before.queue_alive,true);
 assert.equal(await page.locator('html').getAttribute('lang'),'en');
 assert.equal(await page.evaluate(()=>typeof window.require),'undefined');
 record('authenticated_isolated_renderer');
 await page.locator('#new-project').click();await page.locator('#create-name').fill('Desktop validation');await page.locator('#create-form button').last().click();
 await page.locator('#project option').filter({hasText:'Desktop validation'}).waitFor({state:'attached'});
 const projects=(await api('/api/projects')).value;const project=projects.find(p=>p.title==='Desktop validation');assert.ok(project);
 record('create_persistent_project',{project_id:project.id});
 await page.locator('[data-locale="zh-CN"]').click();assert.equal(await page.locator('html').getAttribute('lang'),'zh-CN');
 await page.screenshot({path:path.join(out,'desktop-chinese.png')});
 await page.locator('[data-locale="en"]').click();
 await page.screenshot({path:path.join(out,'desktop-english.png')});
 record('english_chinese_switch');
 for(const route of ['/#new','/#library','/#data','/#advisor','/preparation.html#benchmark','/preparation.html#knowledge','/#model']){
   await page.goto(beforeUrl()+route);await page.waitForLoadState('domcontentloaded');
   assert.equal(await page.locator('#auth-dialog[open]').count(),0);
   assert.equal(await page.locator('body').evaluate(e=>e.scrollWidth<=innerWidth+2),true,route);
   record('existing_feature_route',{route});
 }
 await page.goto(beforeUrl()+'/preparation.html#knowledge');
 const results=await api('/api/knowledge/search',{query:'RNA cell annotation reference transfer',domains:['scrna'],limit:3});
 assert.equal(results.status,200);record('bundled_local_method_search',{response_keys:Object.keys(results.value)});
 await closeClient();
 const after=(await api('/api/desktop/status')).value;assert.equal(after.pid,before.pid);record('close_window_keeps_service');
 await launch();assert.equal((await api('/api/desktop/status')).value.pid,before.pid);
 assert.equal((await api('/api/projects')).value.filter(x=>x.id===project.id).length,1);
 record('reconnect_preserves_project_and_service');
 await page.screenshot({path:path.join(out,'desktop-reconnected.png')});
 record('completed',{service_pid:before.pid});
 // Keep the final window available for native visual inspection.
 await closeClient();
 process.exit(0);
})().catch(async e=>{checks.push({name:'exception',status:'failed',message:e.stack});fs.writeFileSync(path.join(out,'checks.json'),JSON.stringify(checks,null,2));console.error(e);if(desktop)desktop.process().kill();process.exit(1);});
function beforeUrl(){return JSON.parse(fs.readFileSync(path.join(data,'connection.json'))).url}

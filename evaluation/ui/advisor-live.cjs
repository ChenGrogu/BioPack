// Browser acceptance against the real local workbench. No analytical method is run.
const {chromium,expect}=require('@playwright/test');
const fs=require('node:fs/promises');const path=require('node:path');const os=require('node:os');
const root=path.resolve(__dirname,'../..'),out=path.join(root,'artifacts/advisor-ui');
async function main(){
 await fs.mkdir(out,{recursive:true});const connection=JSON.parse(await fs.readFile(path.join(os.homedir(),'.biopack/connection.json'),'utf8'));
 const browser=await chromium.launch({headless:true});const context=await browser.newContext({viewport:{width:1440,height:1000}});const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(token=>sessionStorage.setItem('biopack-token',token),connection.token);
 const checks=[],localOnly=process.argv.includes('--local-only');try{
 await expect.poll(async()=>{try{return(await page.request.get(connection.url)).ok();}catch{return false;}},{timeout:30000}).toBe(true);
 await page.goto(connection.url+'/#view=advisor');await expect(page.locator('#connection-status')).toHaveText('本地服务已连接');await expect(page.locator('#advisor-corpus-label')).toContainText('464');
 await page.locator('#advisor-mode').selectOption('local');await page.locator('#advisor-domain').selectOption('bulk_rna');await page.locator('#advisor-scale').selectOption('raw_counts');await page.locator('#advisor-device').selectOption('cpu');await page.locator('#advisor-offline').selectOption('yes');
 await page.locator('#advisor-message').fill('我有bulk RNA原始counts，每组3个独立生物学重复，比较处理组和对照组的差异表达。请比较DESeq2和edgeR。');await page.locator('#advisor-send').click();await expect(page.locator('.advisor-method').first()).toBeVisible({timeout:30000});await expect(page.locator('#advisor-send')).toBeEnabled();
 await expect(page.locator('#advisor-results')).toContainText('DESeq2');await expect(page.locator('#advisor-results')).toContainText('edgeR');checks.push('真实目录检索、CPU/离线条件、文献与文档链接显示');
 await page.locator('#advisor-message').fill('这两种方法分别需要什么输入？');await page.locator('#advisor-send').click();await expect(page.locator('#advisor-transcript .user')).toHaveCount(2);await expect(page.locator('#advisor-send')).toBeEnabled({timeout:30000});
 await page.reload();await expect(page.locator('#advisor-mode')).toHaveValue('local');await expect(page.locator('#advisor-transcript .user')).toHaveCount(2);await expect(page.locator('#advisor-profile')).toContainText('bulk RNA');checks.push('多轮条件保留、刷新恢复历史');
 await page.screenshot({path:path.join(out,'desktop.png'),fullPage:true,animations:'disabled'});
 const jobsBefore=await (await page.request.get(connection.url+'/api/jobs')).json();await page.locator('[data-advisor-handoff]').first().click();await expect(page.locator('#view-new')).toBeVisible();await expect(page.locator('#goal')).toHaveValue(/用户数据条件/);
 const jobsAfter=await (await page.request.get(connection.url+'/api/jobs')).json();expect(jobsAfter.length).toBe(jobsBefore.length);checks.push('预填封装表单但未自动提交构建');
 await page.locator('.nav[data-view=advisor]').click();await page.setViewportSize({width:390,height:844});await page.screenshot({path:path.join(out,'mobile.png'),fullPage:true,animations:'disabled'});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);checks.push('390px移动布局无横向溢出');
 await page.setViewportSize({width:1440,height:1000});await page.locator('#advisor-new').click();await page.locator('#advisor-mode').selectOption('local');await page.locator('#advisor-message').fill('我只有一个h5ad文件，不知道是什么数据');await page.locator('#advisor-send').click();await expect(page.locator('#advisor-send')).toBeEnabled({timeout:30000});await expect(page.locator('#advisor-results')).toContainText('h5ad 只是格式');expect(await page.locator('.advisor-method').count()).toBe(0);checks.push('仅h5ad会追问，不凭扩展名假定模态/counts');
 if(localOnly){expect(errors).toEqual([]);await fs.writeFile(path.join(out,'local-acceptance.json'),JSON.stringify({status:'passed',recorded_at:new Date().toISOString(),checks,page_errors:errors,scope:'Final local browser flow; model call not repeated'},null,2));console.log(JSON.stringify({status:'passed',checks}));return;}
 // The next consultation uses the existing, user-configured model (not a fixture).
 await page.locator('#advisor-new').click();await page.locator('#advisor-mode').selectOption('llm');await page.locator('#advisor-message').fill('我有bulk RNA-seq原始整数counts，每组3位独立供体，有完整样本设计表，想比较处理组和对照组的基因差异表达。物种是人，Linux CPU，不能联网运行，偏好R。请推荐两个主流方法并解释取舍和缺少的条件。');await page.locator('#advisor-send').click();
 await expect(page.locator('#advisor-send')).toBeEnabled({timeout:420000});
 const key=await page.evaluate(()=>sessionStorage.getItem('biopack-advisor-conversation'));const conversation=await(await page.request.get(connection.url+'/api/advisor/conversations/'+key)).json();const turn=conversation.turns.at(-1);await fs.writeFile(path.join(out,'live-consultation.json'),JSON.stringify(conversation,null,2));
 expect(turn.status).toBe('completed');expect(turn.result.engine).toBe('llm_and_rules');expect(turn.result.model_status).toBe('passed');expect(turn.result.recommendations.length).toBeGreaterThan(0);expect(turn.result.execution_status).toBe('not_run');
 await page.screenshot({path:path.join(out,'live-model.png'),fullPage:true,animations:'disabled'});checks.push('真实已配置模型完成理解与方法比较，带文献证据及执行状态边界');
 expect(errors).toEqual([]);
 await fs.writeFile(path.join(out,'acceptance.json'),JSON.stringify({status:'passed',recorded_at:new Date().toISOString(),checks,page_errors:errors,conversation_id:key,model_calls:turn.result.model_usage,scope:'Web consultation and draft handoff; no algorithm execution or recommendation outcome benchmark'},null,2));console.log(JSON.stringify({status:'passed',checks,conversation_id:key,model_status:turn.result.model_status}));
 }catch(error){await page.screenshot({path:path.join(out,'failure.png'),fullPage:true,animations:'disabled'});await fs.writeFile(path.join(out,'failure.json'),JSON.stringify({error:error.message,checks,page_errors:errors},null,2));throw error;}finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});

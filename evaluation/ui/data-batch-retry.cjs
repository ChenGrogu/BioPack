const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const [connection,folder,...options]=process.argv.slice(2),c=JSON.parse(fs.readFileSync(connection)),out=path.resolve(folder);
assert.match(c.url,/^http:\/\/127\.0\.0\.1:\d+$/);fs.mkdirSync(out);
const file=(name,value)=>({name,mimeType:'text/csv',buffer:Buffer.from('id,F1,F2,F3\nO1,'+value+',0,7\nO2,1,5,4\n')});
const valid=file('valid.csv','2'),bad=file('mixed.csv','abc');
const record={localJS:options.includes('--source-js'),errors:[],checks:[]};
(async()=>{const b=await chromium.launch(),p=await b.newPage({viewport:{width:1450,height:1060}}),l=x=>p.locator(x);p.setDefaultTimeout(15000);
p.on('pageerror',e=>record.errors.push(e.message));
try{
 if(record.localJS)for(const name of ['data.js','translations.js'])await p.route('**/'+name+'*',route=>route.fulfill({path:path.resolve(__dirname,'../../biopack/web/static',name),contentType:'application/javascript'}));
 assert((await p.request.post(c.url+'/api/session',{headers:{Authorization:'Bearer '+c.token}})).ok());
 await p.goto(c.url+'/#data');await l('[data-locale="zh-CN"]').click();
 async function select(files){await l('#prepare-files').setInputFiles(files);await p.waitForFunction(()=>!document.querySelector('#prepare-files').disabled && !document.querySelector('#prepare-files').value)}
 const cards=l('.data-dataset'),button=l('#prepare-data'),error=l('#data-error');
 await select([valid,bad]);assert.equal(await cards.count(),0);assert(await button.isDisabled());assert.match(await error.innerText(),/mixed.csv.*本批文件未添加/);record.checks.push('empty batch rollback');
 await select([valid]);assert.equal(await cards.count(),1);assert(await button.isEnabled());assert.equal(await error.innerText(),'');
 const card=cards.first();await card.locator('.data-kind').selectOption('rna_bulk');const semantics=card.locator('.data-semantics');
 const value=JSON.stringify({...JSON.parse(await semantics.inputValue()),species:'synthetic_fixture',feature_namespace:'test_ids',feature_version:'test_1'});
 await semantics.fill(value);await card.locator('.data-obs').setInputFiles({name:'annotations.tsv',mimeType:'text/tab-separated-values',buffer:Buffer.from('id\tsample_id\tgroup\nO2\tSampleB\tB\nO1\tSampleA\tA\n')});
 async function retained(){assert.equal(await semantics.inputValue(),value);assert.equal(await card.locator('.data-kind').inputValue(),'rna_bulk');assert.equal(await card.locator('.data-obs').evaluate(el=>el.files[0]?.name),'annotations.tsv');assert(await button.isEnabled())}
 await select([valid,bad]);assert.match(await error.innerText(),/mixed.csv/);assert.equal(await cards.count(),1);await retained();record.checks.push('existing draft preserved');await error.scrollIntoViewIfNeeded();await p.screenshot({path:path.join(out,'retained.png')});
 await l('[data-locale="en"]').click();await select([bad,valid]);assert.match(await error.innerText(),/This batch was not added/);await retained();record.checks.push('English and reversed order');
 await select(Array.from({length:8},(_,i)=>file('extra'+i+'.csv','2')));assert.match(await error.innerText(),/8/);assert.equal(await cards.count(),1);await retained();record.checks.push('eight file limit');
 await select([file('second.csv','3')]);assert.equal(await cards.count(),2);await retained();await cards.last().locator('[data-remove-dataset]').click();await retained();record.checks.push('attachment retained after add and remove');
 await l('#prepare-goal').fill('UI batch retry test');let [resp]=await Promise.all([p.waitForResponse(q=>q.url().endsWith('/api/data/prepare')),button.click()]);assert(resp.ok());let result=await resp.json();assert.equal(result.datasets.length,1);assert.equal(result.status,'passed');await l('#data-downloads').waitFor();record.id=result.prepared_id;record.checks.push('real conversion after retry');assert.deepEqual(record.errors,[]);record.status='passed';
}catch(e){record.failure=e.message;process.exitCode=1;await p.screenshot({path:path.join(out,'failure.png')})}finally{fs.writeFileSync(path.join(out,'report.json'),JSON.stringify(record,null,2));console.log(record);await b.close()}})();

const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {probe,externalURL,ensureService}=require('../service.cjs');
test('external navigation permits web URLs, never local files or credentials',()=>{
  for(const u of ['file:///C:/secrets','javascript:alert(1)','http://user:secret@example.org','http://localhost:8765','http://127.0.0.1:88'])assert.equal(externalURL(u),false);
  assert.equal(externalURL('https://github.com/ChenGrogu/BioPack'),true);
});
test('probe requires authenticated ready service with expected identity',async()=>{
  const folder=fs.mkdtempSync(path.join(os.tmpdir(),'biopack-desktop-')),file=path.join(folder,'connection.json');
  try{
    fs.writeFileSync(file,JSON.stringify({url:'http://127.0.0.1:23456',token:'a'.repeat(32)}));
    assert.equal(await probe(file,async()=>({ok:false})),null);
    assert.equal(await probe(file,async()=>({ok:true,json:async()=>({kind:'unrelated',queue_alive:true})})),null);
    const found=await probe(file,async(url,options)=>{assert.equal(options.headers.Authorization,'Bearer '+'a'.repeat(32));assert.equal(options.redirect,'error');return {ok:true,json:async()=>({kind:'biopack-desktop-service',queue_alive:true})}});
    assert.equal(found.origin,'http://127.0.0.1:23456');
  }finally{fs.rmSync(folder,{recursive:true,force:true})}
});
test('incomplete program package fails before submission or state deletion',async()=>{
  const folder=fs.mkdtempSync(path.join(os.tmpdir(),'biopack-desktop-'));
  try{await assert.rejects(ensureService({dataDir:folder,python:path.join(folder,'missing.exe')}),/Bundled Python is missing/);assert.equal(fs.existsSync(folder),true)}
  finally{fs.rmSync(folder,{recursive:true,force:true})}
});

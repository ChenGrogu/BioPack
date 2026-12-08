'use strict';
const fs=require('node:fs'),path=require('node:path'),{spawn}=require('node:child_process');
const {connection}=require('./connection.cjs');
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function probe(filename,fetcher=fetch){
  try {
    const c=connection(filename);
    const r=await fetcher(c.origin+'/api/desktop/status',{headers:{Authorization:'Bearer '+c.token},signal:AbortSignal.timeout(2000),redirect:'error'});
    if(!r.ok)return null;
    const status=await r.json();
    if(status.kind!=='biopack-desktop-service'||!status.queue_alive)return null;
    return {...c,status};
  } catch {return null}
}
async function ensureService({dataDir,python,env=process.env,timeout=90000}){
  fs.mkdirSync(dataDir,{recursive:true});
  const filename=path.join(dataDir,'connection.json');
  let c=await probe(filename);
  if(c){
    if(path.resolve(c.status.data_dir)!==path.resolve(dataDir))throw Error('Service workspace does not match the selected data folder.');
    return c;
  }
  if(!fs.existsSync(python))throw Error('Bundled Python is missing. Extract the complete BioPack package.');
  const log=fs.openSync(path.join(dataDir,'service.log'),'a');
  let child;
  try {
    child=spawn(python,['-m','biopack.desktop_service','--data-dir',dataDir],{
      detached:true,windowsHide:true,cwd:dataDir,env:{...env,PYTHONUNBUFFERED:'1',PYTHONIOENCODING:'utf-8',PYTHONNOUSERSITE:'1'},
      stdio:['ignore',log,log]});
  } finally {fs.closeSync(log)}
  let startupError;
  child.on('error',e=>{startupError=e});child.unref();
  const deadline=Date.now()+timeout;
  while(Date.now()<deadline){
    c=await probe(filename);
    if(c){
      if(path.resolve(c.status.data_dir)!==path.resolve(dataDir))throw Error('Service workspace mismatch.');
      return c;
    }
    if(startupError)throw startupError;
    if(child.exitCode!==null&&child.exitCode!==0)throw Error('The local service failed to start. See service.log in the data folder.');
    await wait(300);
  }
  throw Error('The local service did not become ready. Its log and tasks are preserved in '+dataDir);
}
function externalURL(value){
  try {const u=new URL(value);return ['https:','http:'].includes(u.protocol)&&!u.username&&!u.password&&!['localhost','127.0.0.1','[::1]'].includes(u.hostname)}catch{return false}
}
module.exports={ensureService,probe,externalURL};

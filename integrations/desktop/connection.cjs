'use strict';
const fs=require('node:fs');
function connection(path){
 const stat=fs.statSync(path);if(!stat.isFile()||stat.size>65536)throw Error('Choose a local BioPack connection.json');
 const value=JSON.parse(fs.readFileSync(path,'utf8'));const url=new URL(value.url);
 if(url.protocol!=='http:'||!['127.0.0.1','localhost','[::1]'].includes(url.hostname)||url.username||url.password||!['','/'].includes(url.pathname)||url.search||url.hash)throw Error('Only an HTTP loopback BioPack service is allowed');
 if(typeof value.token!=='string'||value.token.length<20||/[\r\n]/.test(value.token))throw Error('Invalid local connection token');
 return {origin:url.origin,token:value.token};
}
function allowed(origin,url){try{return new URL(url).origin===origin}catch{return false}}
module.exports={connection,allowed};

const {test} = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const {Client,validateConnection} = require('../client');

test('reject remote connection and credentials embedded in URL',()=>{
  for(const url of ['https://example.com','http://user:pass@localhost','http://localhost.evil.com']) assert.throws(()=>validateConnection({url,token:'x'.repeat(32)}));
});
test('client uses bearer auth and sends unchanged standard submission',async()=>{
  const payload={mode:'run',tool_id:'method',validation:'builtin'};
  const server=http.createServer(async(req,res)=>{assert.equal(req.headers.authorization,'Bearer '+'x'.repeat(32));assert.equal(req.url,'/api/jobs');let text='';for await(const chunk of req)text+=chunk;assert.deepEqual(JSON.parse(text),payload);res.setHeader('Content-Type','application/json');res.end(JSON.stringify({id:'actual-http-roundtrip',status:'queued'}));});
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  try{const client=new Client({url:`http://127.0.0.1:${server.address().port}`,token:'x'.repeat(32)});const result=await client.request('/jobs',{method:'POST',body:payload});assert.equal(result.status,'queued');}finally{server.close();}
});

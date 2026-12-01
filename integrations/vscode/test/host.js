const assert=require('node:assert/strict');
const vscode=require('vscode');
const fs=require('node:fs/promises');
const path=require('node:path');
exports.run=async()=>{
  const extension=vscode.extensions.getExtension('biopack-local.biopack-console');assert.ok(extension,'Extension discovered');
  await extension.activate();assert.ok(extension.isActive,'Real extension host activation');
  const commands=await vscode.commands.getCommands(true);for(const name of ['biopack.open','biopack.start','biopack.submit','biopack.refresh','biopack.inspect','biopack.cancel'])assert.ok(commands.includes(name),name);
  await vscode.commands.executeCommand('biopack.refresh');
  const {Client,readConnection}=require('../client');const client=new Client(await readConnection());
  const jobs=await client.request('/jobs');assert.ok(jobs.length>0,'Real API jobs exist');
  const job=jobs.find(j=>j.status==='passed');assert.ok(job,'Actual passed container job is available');
  await vscode.commands.executeCommand('biopack.inspect',job);
  const doc=vscode.window.activeTextEditor.document;assert.equal(doc.languageId,'json');assert.equal(JSON.parse(doc.getText()).id,job.id);
  await fs.writeFile(path.resolve(__dirname,'../../../artifacts/vscode-host-result.json'),JSON.stringify({status:'passed',vscode_version:vscode.version,extension_version:extension.packageJSON.version,checks:['real extension host activation','commands registered','authenticated live backend refresh','actual container job inspection in editor'],job_id:job.id,not_tested:['interactive PDF QuickPick flow','remote workspace']},null,2));
};

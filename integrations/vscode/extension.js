'use strict';
const vscode = require('vscode');
const path = require('node:path');
const fs = require('node:fs');
const {spawn} = require('node:child_process');
const {Client, readConnection} = require('./client');

function activate(context) {
  const output = vscode.window.createOutputChannel('BioPack');
  const changed = new vscode.EventEmitter();
  let entries = [];
  const configuration = () => vscode.workspace.getConfiguration('biopack');
  async function client() {
    const connection = await readConnection(configuration().get('connectionFile'));
    await context.secrets.store('biopack.local-token', connection.token);
    return new Client({...connection, token: await context.secrets.get('biopack.local-token')});
  }
  const provider = {
    onDidChangeTreeData: changed.event,
    getChildren: () => entries,
    getTreeItem: item => {
      const label = item.payload.mode === 'run' ? '运行 ' + item.payload.tool_id : item.payload.goal;
      const row = new vscode.TreeItem(label || item.id);
      row.description = item.status; row.tooltip = `${item.id}\n${label}\n${new Date(item.created * 1000).toLocaleString()}`;
      row.contextValue = ['queued','running','cancelling'].includes(item.status) ? 'cancellable' : 'finished';
      row.iconPath = new vscode.ThemeIcon(item.status === 'passed' ? 'pass' : ['failed','blocked'].includes(item.status) ? 'warning' : 'history');
      row.command = {command:'biopack.inspect', title:'查看记录', arguments:[item]};
      return row;
    }
  };
  const view = vscode.window.createTreeView('biopack.jobs', {treeDataProvider:provider});
  async function refresh(silent = false) {
    try { entries = await (await client()).request('/jobs'); changed.fire(); view.message = '与网页共用同一任务队列'; }
    catch (error) { view.message = '本地服务未连接；请启动 BioPack'; if (!silent) throw error; }
  }
  function command(name, handler) {
    context.subscriptions.push(vscode.commands.registerCommand(name, async(...args) => {
      if (!vscode.workspace.isTrusted) return vscode.window.showErrorMessage('请先信任工作区，再启动服务或提交计算任务。');
      try { return await handler(...args); } catch (error) { output.appendLine(error.message); vscode.window.showErrorMessage('BioPack: ' + error.message); }
    }));
  }
  command('biopack.open', async() => {const c = await client(); await vscode.env.openExternal(vscode.Uri.parse(c.url + '/#token=' + encodeURIComponent(c.token)));});
  command('biopack.connect', async() => {const picked=await vscode.window.showOpenDialog({canSelectMany:false, filters:{'BioPack connection':['json']}, title:'选择本机 BioPack connection.json'});if(!picked)return;await readConnection(picked[0].fsPath);await configuration().update('connectionFile',picked[0].fsPath,vscode.ConfigurationTarget.Global);await refresh();});
  command('biopack.start', async() => {
    const root = configuration().get('projectRoot') || vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
    if (!root) throw new Error('在设置中填写 biopack.projectRoot，或打开 BioPack 项目目录');
    const python = configuration().get('pythonPath') || path.join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
    if (!fs.existsSync(python)) throw new Error('找不到 Python 环境；请设置 biopack.pythonPath');
    const child = spawn(python, ['-m','biopack.web.server','--open'], {cwd:root, detached:true, windowsHide:true, stdio:'ignore'});
    child.on('error', e => vscode.window.showErrorMessage('BioPack 服务启动失败: '+e.message)); child.unref();
    vscode.window.showInformationMessage('BioPack 正在启动；网页和任务队列独立于编辑器运行。');
    setTimeout(()=>refresh(true), 4000);
  });
  command('biopack.submit', async(uri) => {
    const c = await client(); await c.request('/health');
    let selected = uri?.scheme === 'file' && uri.fsPath.toLowerCase().endsWith('.pdf') ? [uri] : [];
    if (!selected.length) {
      const choice=await vscode.window.showQuickPick(['GitHub 仓库','论文 PDF','PDF + GitHub 仓库'],{title:'BioPack · 方法来源'}); if(!choice)return;
      if(choice.includes('PDF')) {selected=await vscode.window.showOpenDialog({canSelectMany:true,filters:{'论文':['pdf']}});if(!selected?.length)return;}
      if(choice==='论文 PDF') uri={pdfOnly:true};
    }
    const repository = uri?.pdfOnly ? '' : await vscode.window.showInputBox({title:'GitHub 仓库',prompt:selected.length?'可留空，仅使用所选 PDF':'输入仓库根 URL',placeHolder:'https://github.com/organization/method',validateInput:value=>value&&!/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+$/.test(value)?'请输入 GitHub 仓库根 URL':undefined});
    if(repository===undefined||(!repository&&!selected.length))return;
    const revision=repository?await vscode.window.showInputBox({title:'版本（可选）',prompt:'tag / commit，留空解析并固定当前 HEAD'}):'';if(revision===undefined)return;
    const goal=await vscode.window.showInputBox({title:'希望封装什么功能？',prompt:'说明输入语义与目标。默认 Linux CPU，运行时离线，Docker + SIF，内置小数据验证。',placeHolder:'例如：使用该方法的 scRNA 参考转移注释，输入为 counts h5ad'});if(!goal)return;
    const mode=await vscode.window.showQuickPick([{label:'开始完整封装',value:'package',description:'调用模型、构建 Docker/SIF 并测试'},{label:'先做能力分类',value:'classify',description:'调用模型识别入口与接口，不构建镜像'}],{title:'提交任务'});if(!mode)return;
    await vscode.window.withProgress({location:vscode.ProgressLocation.Notification,title:'BioPack 正在上传并提交'},async()=>{
      const pdf_ids=[];for(const file of selected)pdf_ids.push((await c.upload(file.fsPath)).id);
      const job=await c.request('/jobs',{method:'POST',body:{mode:mode.value,goal,pdf_ids,repositories:repository?[{url:repository,revision:revision||'HEAD'}]:[],validation:'builtin'}});
      output.appendLine(`任务 ${job.id} 已提交。接口、数据来源与各阶段验证见任务记录。`);await refresh();
      vscode.window.showInformationMessage('BioPack 任务已排队；可以在侧栏或网页查看。');
    });
  });
  command('biopack.refresh', () => refresh());
  command('biopack.inspect', async item => {if(!item)return;const data=await(await client()).request('/jobs/'+item.id);const doc=await vscode.workspace.openTextDocument({language:'json',content:JSON.stringify(data,null,2)});await vscode.window.showTextDocument(doc,{preview:true});});
  command('biopack.cancel', async item => {if(!item)return;await(await client()).request('/jobs/'+item.id+'/cancel',{method:'POST'});await refresh();});
  const timer=setInterval(()=>{if(view.visible)refresh(true);},6000);
  context.subscriptions.push(view,changed,output,{dispose:()=>clearInterval(timer)});
  refresh(true);
}
module.exports = {activate};

'use strict';
const {app,BrowserWindow,session,dialog,Menu,shell}=require('electron');
const fs=require('node:fs'),path=require('node:path');
const {connection,allowed}=require('./connection.cjs');
const {ensureService,externalURL}=require('./service.cjs');
function argument(name){const i=process.argv.indexOf(name);if(i<0)return null;if(!process.argv[i+1]||process.argv[i+1].startsWith('--'))throw Error('Missing '+name+' value');return process.argv[i+1]}
const dataDir=path.resolve(argument('--data-dir')||process.env.BIOPACK_DESKTOP_DATA_DIR||path.join(process.env.LOCALAPPDATA||app.getPath('appData'),'BioPack'));
fs.mkdirSync(dataDir,{recursive:true});app.setPath('userData',path.join(dataDir,'desktop-profile'));
const preferences=path.join(dataDir,'desktop-settings.json');
function savedConnection(){try{return JSON.parse(fs.readFileSync(preferences,'utf8')).connectionFile||null}catch{return null}}
app.setName('BioPack');app.setAppUserModelId('org.biopack.desktop');
let win,current,managed=false;
const locked=app.requestSingleInstanceLock();
if(!locked)app.quit();
app.on('second-instance',()=>{if(win){if(win.isMinimized())win.restore();win.show();win.focus()}});
async function external(url){if(externalURL(url))await shell.openExternal(url)}
async function connect(c,isManaged,connectionFile=null){
  const ses=session.fromPartition('persist:biopack-workbench');
  ses.setPermissionRequestHandler((_wc,_permission,callback)=>callback(false));ses.setPermissionCheckHandler(()=>false);
  ses.webRequest.onBeforeRequest((details,callback)=>callback({cancel:!allowed(c.origin,details.url)}));
  const response=await ses.fetch(c.origin+'/api/session',{method:'POST',headers:{Authorization:'Bearer '+c.token},redirect:'error'});
  if(!response.ok)throw Error('Cannot authenticate to the local BioPack service. Check that it is running.');
  current=c;managed=isManaged;
  fs.writeFileSync(preferences,JSON.stringify({connectionFile:isManaged?null:connectionFile},null,2));
  if(!win){
    win=new BrowserWindow({width:1500,height:1000,minWidth:1000,minHeight:700,show:false,backgroundColor:'#ffffff',title:'BioPack',icon:path.join(__dirname,'icon.png'),
      webPreferences:{session:ses,nodeIntegration:false,contextIsolation:true,sandbox:true,webSecurity:true,allowRunningInsecureContent:false,webviewTag:false}});
    win.webContents.setWindowOpenHandler(({url})=>{if(allowed(current.origin,url)){win.loadURL(url)}else{external(url)}return {action:'deny'}});
    win.webContents.on('will-navigate',(event,url)=>{if(!allowed(current.origin,url)){event.preventDefault();external(url)}});
    win.webContents.on('will-attach-webview',event=>event.preventDefault());
    ses.on('will-download',(_event,item)=>{item.setSaveDialogOptions({defaultPath:path.join(app.getPath('downloads'),path.basename(item.getFilename()))})});
  }
  menu();await win.loadURL(c.origin+'/workbench.html');win.show();
}
async function local(){
  const python=app.isPackaged?path.join(process.resourcesPath,'python','python.exe'):process.env.BIOPACK_DESKTOP_PYTHON;
  if(!python)throw Error('For development, set BIOPACK_DESKTOP_PYTHON, or use --connection. The release includes Python.');
  const git=path.join(process.resourcesPath,'git','cmd');
  const env={...process.env,PATH:[path.dirname(python),...(fs.existsSync(git)?[git]:[]),process.env.PATH].join(path.delimiter)};
  const c=await ensureService({dataDir,python,env});
  if(c.status.version!==app.getVersion().replace('-dev.','.dev')&&app.isPackaged){
    await dialog.showMessageBox({type:'info',title:'BioPack service version',message:'Existing tasks are using BioPack '+c.status.version,detail:'The running service is preserved. When tasks finish, use “Stop local service and exit” and reopen to use this package.'});
  }
  await connect(c,true);
}
function action(fn){return ()=>Promise.resolve().then(fn).catch(e=>dialog.showErrorBox('BioPack',e.message))}
function guide(){
  const help=new BrowserWindow({parent:win,width:960,height:780,title:'BioPack — User guide',backgroundColor:'#ffffff',webPreferences:{nodeIntegration:false,contextIsolation:true,sandbox:true}});
  help.webContents.setWindowOpenHandler(({url})=>{external(url);return {action:'deny'}});
  help.webContents.on('will-navigate',(event,url)=>{event.preventDefault();external(url)});
  help.loadFile(path.join(process.resourcesPath,'USER-GUIDE.html'));
}
function menu(){
  const go=route=>()=>win.loadURL(current.origin+route);
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    {label:'BioPack',submenu:[{label:'Research projects / 研究项目',click:go('/workbench.html')},
      {label:'Connect to existing workspace… / 连接已有工作台',click:action(async()=>{const r=await dialog.showOpenDialog(win,{title:'Select local connection.json',properties:['openFile'],filters:[{name:'BioPack connection',extensions:['json']}]});if(!r.canceled)await connect(connection(r.filePaths[0]),false,r.filePaths[0])})},
      {label:'Open local workspace / 打开本地工作台',click:action(local)},
      {label:'Open data folder / 打开数据目录',click:()=>shell.openPath(current.status?.data_dir||dataDir)},
      {type:'separator'},{label:'Stop local service and exit / 停止本地服务并退出',enabled:managed,click:action(async()=>{
        const r=await fetch(current.origin+'/api/desktop/stop',{method:'POST',headers:{Authorization:'Bearer '+current.token},signal:AbortSignal.timeout(6000)});
        if(!r.ok)throw Error((await r.json()).detail||'Cannot stop local service');app.quit();})},
      {label:'Close window (tasks continue) / 关闭窗口，任务继续',role:'quit'}]},
    {label:'Tools / 工具',submenu:[{label:'Package a method / 方法封装',click:go('/#new')},{label:'Methods & images / 方法与镜像',click:go('/#library')},{label:'Data preparation / 数据转换',click:go('/#data')},{label:'Method advisor / 方法推荐',click:go('/#advisor')},{label:'Benchmark preparation',click:go('/preparation.html#benchmark')},{label:'Local method index / 本地方法索引',click:go('/preparation.html#knowledge')},{label:'Model API',click:go('/#model')}]},
    {label:'View / 视图',submenu:[{role:'reload'},{role:'resetZoom'},{role:'zoomIn'},{role:'zoomOut'},{role:'togglefullscreen'}]},
    {label:'Help / 帮助',submenu:[{label:'User guide / 使用说明',click:guide},{label:'GitHub',click:()=>external('https://github.com/ChenGrogu/BioPack')},{label:'About BioPack',click:()=>dialog.showMessageBox(win,{type:'info',title:'BioPack',message:'BioPack '+app.getVersion(),detail:'Local desktop workbench\nService: '+(current.status?.version||'external')+'\nClosing the window keeps tasks running. Docker/SIF runtimes and model access are configured separately.'})}]}]));
}
if(locked)app.whenReady().then(async()=>{const file=argument('--connection')||process.env.BIOPACK_CONNECTION_FILE||savedConnection();if(file)await connect(connection(file),false,file);else await local()}).catch(async error=>{
  const choice=await dialog.showMessageBox({type:'error',title:'BioPack could not start',message:error.message,detail:'Data folder: '+dataDir,buttons:['Close','Open local workspace'],defaultId:0,cancelId:0});
  if(choice.response===1){try{await local();return}catch(e){dialog.showErrorBox('BioPack',e.message)}}app.quit();});
app.on('window-all-closed',()=>app.quit());

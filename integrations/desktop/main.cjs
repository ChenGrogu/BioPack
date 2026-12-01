'use strict';
const {app,BrowserWindow,session,dialog,Menu}=require('electron');
const path=require('node:path'),os=require('node:os');
const {connection,allowed}=require('./connection.cjs');
// This process never launches, owns, or terminates BioPack's background worker.
let win;
async function start(){
 const index=process.argv.indexOf('--connection');
 let filename=index>=0?process.argv[index+1]:process.env.BIOPACK_CONNECTION_FILE||path.join(os.homedir(),'.biopack','connection.json');
 if(!filename)throw Error('Missing --connection path');
 const c=connection(filename),ses=session.fromPartition('persist:biopack-workbench');
 ses.setPermissionRequestHandler((_wc,_permission,callback)=>callback(false));
 ses.setPermissionCheckHandler(()=>false);
 ses.webRequest.onBeforeRequest((details,callback)=>callback({cancel:!allowed(c.origin,details.url)}));
 // The bearer token stays in the main process; renderer uses an HttpOnly cookie.
 const response=await ses.fetch(c.origin+'/api/session',{method:'POST',headers:{Authorization:'Bearer '+c.token},redirect:'error'});
 if(!response.ok)throw Error('Cannot authenticate to the local BioPack service. Start biopack web and check the connection file.');
 win=new BrowserWindow({width:1500,height:1000,minWidth:850,minHeight:650,show:false,backgroundColor:'#f5f7f4',title:'BioPack · 研究项目',
   webPreferences:{session:ses,nodeIntegration:false,contextIsolation:true,sandbox:true,webSecurity:true,allowRunningInsecureContent:false,webviewTag:false}});
 win.webContents.setWindowOpenHandler(()=>({action:'deny'}));
 win.webContents.on('will-navigate',(event,url)=>{if(!allowed(c.origin,url))event.preventDefault()});
 win.webContents.on('will-attach-webview',event=>event.preventDefault());
 Menu.setApplicationMenu(Menu.buildFromTemplate([{label:'BioPack',submenu:[{role:'reload'},{role:'togglefullscreen'},{type:'separator'},{role:'quit',label:'关闭客户端（后台继续）'}]}]));
 await win.loadURL(c.origin+'/workbench.html');win.show();
}
app.whenReady().then(start).catch(error=>{dialog.showErrorBox('BioPack 连接失败',error.message);app.quit()});
app.on('window-all-closed',()=>app.quit());

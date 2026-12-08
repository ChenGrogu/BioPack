const path=require('node:path');
if(!process.env.BIOPACK_DESKTOP_STAGE)throw Error('Run scripts/build-desktop.py to prepare the bundled runtime.');
module.exports={
  appId:'org.biopack.desktop',productName:'BioPack',executableName:'BioPack',
  artifactName:'BioPack-${version}-windows-x64.${ext}',
  files:['main.cjs','connection.cjs','service.cjs','icon.png','package.json'],
  extraResources:[{from:path.resolve(process.env.BIOPACK_DESKTOP_STAGE),to:'.',filter:['**/*','!**/__pycache__/**','!**/*.pyc']}],
  directories:{output:process.env.BIOPACK_DESKTOP_OUTPUT||'../../dist/desktop'},
  asar:true,win:{target:['dir'],icon:'icon.ico',signAndEditExecutable:true},
  nsis:{oneClick:false,perMachine:false,allowElevation:false,allowToChangeInstallationDirectory:true,deleteAppDataOnUninstall:false},
  npmRebuild:false,
};

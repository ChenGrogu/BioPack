const {defineConfig}=require('@playwright/test');
const path=require('node:path');
const python=path.resolve(__dirname,process.platform==='win32'?'../../.venv/Scripts/python.exe':'../../.venv/bin/python');
const fixture=path.resolve(__dirname,'../model_ui_fixture.py');
module.exports=defineConfig({testDir:'.',testMatch:'*.spec.js',workers:1,timeout:180000,
  webServer:{command:`"${python}" "${fixture}"`,url:'http://127.0.0.1:8766/',reuseExistingServer:!process.env.CI,timeout:30000},
  use:{baseURL:'http://127.0.0.1:8765',headless:true,viewport:{width:1440,height:1100}},reporter:[['list'],['json',{outputFile:'../../artifacts/console-browser-results.json'}]],outputDir:'../../artifacts/console-browser'});

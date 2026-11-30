// An actual UI source-to-container development case, not a mock or held-out benchmark.
const {chromium}=require('@playwright/test');
const fs=require('node:fs/promises');
const path=require('node:path');
const os=require('node:os');
const ROOT=path.resolve(__dirname,'../..');
(async()=>{
 const connection=JSON.parse(await fs.readFile(path.join(os.homedir(),'.biopack/connection.json'),'utf8'));
 const browser=await chromium.launch({headless:true});
 try {
  const page=await browser.newPage({viewport:{width:1440,height:1100}});
  await page.goto(connection.url+'/#token='+connection.token);
  await page.getByText('本地服务已连接',{exact:true}).waitFor();
  await page.locator('#papers').setInputFiles(path.join(ROOT,'artifacts/agent-run-03/sources/sklearn_paper/paper.pdf'));
  await page.locator('#paper-list li').waitFor();
  await page.locator('#repo-url').fill('https://github.com/scikit-learn/scikit-learn');
  await page.locator('[name=revision]').fill('1.6.1');
  await page.locator('#goal').fill('封装 sklearn.cluster.MiniBatchKMeans 这一个完整功能，用于 scRNA / scATAC 已有细胞嵌入的聚类，输入为明确标注 embedding 的 h5ad。与所附论文关系按代码证据核实。请使用 cell_clustering/embedding_partition@1.0.0 的公共 n_clusters 和 seed，保留原始 MiniBatchKMeans 算法，不替换为 KMeans 或其他聚类。Linux CPU，分析运行时离线，生成 Docker 和原生 SIF。只封装这个入口，候选能力 ID 使用 minibatch_kmeans_embedding。用提交的两份不同标准请求实际测试。');
  await page.locator('#validation').selectOption('uploaded');
  await page.locator('#request-files').setInputFiles(['cluster.json','cluster-second.json'].map(n=>path.join(ROOT,'examples/fixtures',n)));
  await page.locator('#data-files').setInputFiles(['embedding.h5ad','cluster-second.h5ad'].map(n=>path.join(ROOT,'examples/fixtures',n)));
  const response=page.waitForResponse(r=>r.url().endsWith('/api/jobs')&&r.request().method()==='POST');
  await page.locator('#submit-job').click();const result=await response;
  if(result.status()!==201)throw Error(await result.text());
  const job=await result.json();await fs.writeFile(path.join(ROOT,'artifacts/console-package-submission.json'),JSON.stringify({job_id:job.id,source:'actual browser form submission',scope:'development integration case, synthetic test inputs, not frozen holdout',payload:job.payload},null,2));
  console.log('Queued actual source packaging job: '+job.id);
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});

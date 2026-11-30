# IReNA 使用阻塞检查与修复

日期：2026-11-23。修复版本：BioPack 0.3.1。

用户提交 main.pdf，目标为“我想使用完整的这个方法”。原任务 `4badba642c114543a39f4202aa719efe` 被阻塞；服务和 Docker 正常，没有进入镜像构建。原任务及模型原始结果保留。

## 找到的问题与修复

1. PDF 已抽取代码链接，但解析器没有继续取得代码。现在根据明确的实现链接证据自动追踪 GitHub，固定 commit；依赖引用不全部追踪。IReNA 实际固定到 `7441264a37676f6e3e2eb34f6e2419e4eb1007a5`，从 15 个候选链接中追踪主仓库，取得 79 个文本文件并登记 22 个二进制资源条目。当前代码不冒充论文年代版本。
2. R 包的 NAMESPACE 和 Rd/Rmd 文档未进入文本快照，影响入口核实。现在保留这些材料和 DESCRIPTION。二进制资源仅登记路径、大小和 SHA-256，未在宿主加载，也没有假定它们已满足模型或参考库需求。
3. 重跑 `9d5fe846f1034d7688cd3fbc05f5f436` 识别出 13 个步骤，但步骤依赖放在仅允许来源 ID 的关系字段中，引发 `E_PLAN: Unknown related source`。现在新增独立 workflow_links；旧输出中两端均为已知 capability ID 的 uses 关系可明确规范化并留记录。未知 ID、虚构引用仍拒绝，数据连接仍标为 not_validated。
4. 网页原先主要呈现原始 JSON，缺少恢复入口。现在展示中文阻塞类别和下一步，支持保留论文与测试上传后修订重试。分类只有部分匹配时显示 partial；无能力记录不会视为 ready。
5. 未匹配任何可执行能力时，不再无意义地探测 Docker。分类、构建、测试和科学一致性继续分开记录。

模型连接还存在多次 WebSocket 超时后回退 HTTP 的现象。一次独立小请求实测约 118 秒；尝试的 `supports_websockets=false` 内置 provider 覆盖没有消除本机重试，所以没有将它作为有效修复写入默认配置。没有修改用户全局模型配置。

## 首次分类修复时的剩余条件

对保存的真实模型响应重新校验后，13 个步骤和 5 条依赖通过结构、身份及原文证据校验。模型仅将 bulk ATAC 差异分析子步骤匹配到现有可执行接口；该匹配仍不是构建或科学验证结果。其余包含伪时间、基因模块构建、motif/footprint 筛边、TF 与模块网络统计等接口缺口，以及 GRN 现有 profile 尚无完整验证器。

RNA-only、RNA+scATAC 和 RNA+bulk ATAC 是不同路线。完整封装还需要选定路线，对缺少的共同接口进行独立定义/验证，准备原方法要求的参考资源，再实际解决 R 及 CLI 依赖并验证原方法一致性。不能仅把整套方法写成一个 GRN 输入输出，或把一个已匹配步骤计为完整成功。

以上描述的是首次分类恢复时的状态。用户随后选择 scRNA-only 路线，本轮已经完成开发者适配、实际 Docker / SIF 构建、两份真实数据原方法对照和三种运行时测试；详情与限制见 [scRNA-only 交付](irena-scrna.md)。仓库资源存在或分类成功本身仍不能代替分析验收。

## 证据与复现

- [回归输出](../artifacts/irena-fix-tests-final.log)：125 passed、1 skipped；跳过的联合表征科学用例不是本次新增跳过。
- [实际来源解析](../artifacts/irena-source-follow-check/sources.json)。
- [保存响应的重新校验](../artifacts/irena-response-revalidation/classification.json)：零新增模型调用，明确记录开发者修复和规范化，不计为新自动执行。
- [恢复任务 ID](../artifacts/irena-recovery-job.json)：原任务、第一次重跑失败和后续重跑分别保留。
- [分层验收](../artifacts/irena-recovery-acceptance.json)：分类修复实际状态与模型调用；后续镜像执行另见 irena-workflow-acceptance.json。

```powershell
.\.venv\Scripts\python.exe -m pytest evaluation/tests -q
cd evaluation/ui
npx playwright test recovery.spec.js --reporter=list
```

浏览器恢复测试需要本次真实任务记录和启动的本地服务；不会另行提交模型任务或构建镜像。刷新已打开网页，进入“任务与记录”查看最新分类和具体阻塞；旧失败任务保留“补充或修订后重试”入口。

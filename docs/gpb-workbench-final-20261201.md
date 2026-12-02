# 新版工作台与投稿材料：实际终态

本轮限定两条既有论文路线，没有扩展方法或实验范围。当前控制端为 **0.8.5.dev8**；此前14项科学能力保留各自尝试版本，最终工程集合为0.8.4rc16。两者不混计自动成功率。

## 已完成的实测

| 选定路线 | 新封装任务 | 完整真实输入 | 分层结果 |
|---|---|---|---|
| 近期类器官论文，edgeR 4.0.2 | recent-workbench-dev8-06 | 31 cultures × 19,417 genes；第二输入为完整16-culture treatment cohort | 新适配器、OCI、原生SIF；两输入×Docker/SingularityCE helper及独立启动器全部通过固定原方法比较 |
| 2020论文，Scanpy 1.4.3 + R Harmony 0.1.1 | historical-workbench-dev8-06 | 8,569 cells × 20,125 genes；第二输入为完整1,303-cell donor-4 cohort | 原任务为partial：科学输出通过，SIF临时空间不足；单独交付恢复后，两输入×两运行时和独立启动器通过 |

近期任务worker耗时672.109 s；历史任务worker到partial为1027.765 s，成功交付恢复另耗362.170 s（含归档复制、转换、登记）。这些区间不包括此前基础环境准备、后续验证与下载，不能作速度排名。两个独立启动器分析分别为8.557 s和29.131 s，属于已有镜像的分析端点，不是封装时间。

共保留12份准备配置，其中7次实际提交；历史01–05未提交，不作失败实验。历史交付另有一次UID解析失败和一次成功恢复。所有失败、旧bundle和原partial状态保留。八个输入–运行时条件各计一次，主输入Docker复用封装内的真实执行；独立启动器各单列一次。未把恢复登记当成新的自动封装成功。

开发介入包括：先前输出列顺序修复并重新冻结dev8、将活动目录移到E盘短路径、向新尝试补充实测R库路径说明、历史SIF改用磁盘临时目录，以及恢复bundle的导出证据定位修复。原方法公式、完整输入、比较器和容差未改。模型仅提出建议，由用户启动执行；本轮是已知来源开发重放。

## 工程、图件与稿件

- 独立wheel安装、目录、网页资源与MCP导入通过；最终完整工程检查 **1,016 passed / 2 skipped**。早期缺终态的99%日志保留，不作为完整检查通过依据。
- 729个已安装文件在两条执行前后保持一致；构建上下文检查通过。科学输入和比较器未更换。
- 图2是同一近期任务的实际界面；图3已撤下文字表格式草图，使用完整结果和独立原程序比较。绘图不重新拟合算法、不抽样点、不更换阈值。图1保留批准框架，但原位图约243 dpi、最小标签约4.15 pt，仍需更高清原图或同布局高清重制。
- 修订Word、Markdown、主表、图注、补充方法和图源清单位于 `manuscript/application-note-20261201-revised/`。图注含alt text。稿件如实记录本次重建对比无FDR < 0.05基因。
- 旧源码、wheel和失败已归档；根目录以最新代码、结果入口和投稿材料为主。活动服务、用户任务和WSL磁盘保留。

## 交付和复跑

源码与wheel入口为 `dist/`。确切测试版本使用冻结源码ZIP及同SHA的0.8.5.dev8 wheel；投稿整理版新增文档、图件与评估助手，控制端和科学代码逐文件校验不变。

大型镜像和完整请求在：

- `D:/BioPack/gpb-workbench-bridge-20261201/deliveries/recent-attempt-06/`
- `D:/BioPack/gpb-workbench-bridge-20261201/deliveries/historical-attempt-06/`

将完整方法目录和数据一起复制到Linux目标机，按包内 `WORKFLOW.md` 提供的相对请求执行：

```bash
python3 run.py --request /path/to/request.json --output /path/to/new-output --runtime docker
# 原生SIF在已配置环境中可选择 --runtime singularity
```

独立启动器不需要BioPack或大模型；Docker和SIF分析在离线条件下验证。原始源码、依赖安装和数据获取需要网络或预先下载资产。SingularityCE 4.6.0经非root Docker helper验证，**不等于直接HPC或Apptainer执行通过**。

详细索引：`results/workbench-20261201/`、根目录 `acceptance.json`；完整原始记录在 `D:/BioPack/gpb-workbench-bridge-20261201/`。未采集货币成本；所有时间端点和模型用量按原始记录报告。

仍需作者提供姓名、单位、资助、利益冲突、贡献及AI使用确认、许可证、公开发布与永久归档标识，并解决图1原始清晰度。当前没有自动投稿，也未执行新的GitHub推送。

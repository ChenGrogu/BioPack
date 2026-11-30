# 方法顾问：从自己的数据选择方法

打开工作台左侧“方法顾问”，或访问 `http://127.0.0.1:8765/#view=advisor`。首次连接使用 `Start-BioPack.cmd` 打开已认证页面。本功能复用现有“大模型 API”设置，支持 Codex 和已配置的兼容 API；不需要另外配置模型。

## 使用流程

1. 描述数据、分析目标和限制，例如：“我有 bulk RNA 原始 counts，每组3位独立供体，想比较处理组与对照组，只有 CPU，必须离线，偏好 R。”不必先知道方法名。
2. 可在“已知条件”选择场景、表示、设备、离线要求和平台。明确选择优先于模型推断；条件改变时也应更新这些选择。
3. 可上传最多3份 h5ad/CSV/TSV，或从“我的数据”点击“带着数据咨询”。程序只检查结构，不能根据 h5ad 后缀、非负整数或相同 barcode 证明生物学含义。
4. 顾问保留上下文，追问关键缺口，并展示候选和排除原因。可继续问某个方法的输入、参考资产、与其他方法的区别。卡片包含论文、官方说明、代码、软件版本组件和核查日期、R/Python/CLI 平台、GPU 条件。
5. “预填封装任务”把方法来源、用户目标和数据条件带到现有封装表单。**它不提交构建或分析**。默认封装验证使用现有内置小数据；如需验证自己的数据，在提交页选择上传标准请求及所需文件。没有 GitHub 入口时显示需要补充的来源。
6. 同来源的部分用法已经入库时，可转到“我的数据”进行真实输入校验与请求生成。来源匹配不表示这个方法的所有功能已封装。

最近咨询保存在本机，可刷新后继续，或导出完整 JSON。每段咨询最多20轮。开始新咨询不会删除旧记录。

## 知识来源与排序

随包分发的 `biopack/advisor/data/catalog.json` 来自已整理的 `research/omics-methods-2026-11-24/deliverables/methods.json`。快照版本为 `2026-11-24.1`，覆盖464个方法、34类分析及六个场景：scRNA/snRNA、scATAC、空间 RNA/ATAC、scMultiome RNA+ATAC、bulk RNA、bulk ATAC。

这里的“资料截至 2026-11-24”是快照日期，软件版本同时保留其组件、来源和逐条核查日期；不是每次咨询实时查到的最新版本。未核实的版本/GPU 条件保持未知，不补造默认值。调查记录不等于穷尽文献，也不等于已验证镜像。

处理过程：对话理解 → 数据条件画像 → 本地目录检索 → 科学前提筛查 → 模型比较候选 → 带来源的建议。检索使用场景、类别、方法别名、目标和输入输出关键词，结合平台/设备偏好；**引用数和期刊等级不参与适用性排序**。模型只能从本轮候选 ID 中选取，不能增加不存在的方法或绕过排除条件。

当前规则检查原始/估计计数与归一化值的区别、gene activity/预测 RNA 与实测 RNA 的区别、条件差异所需生物重复、部分配对前提、空间坐标、参考标签、CPU/GPU 和资产缺口。它们是推荐阶段的保守筛查，不替代精确 contract 的输入验证、原方法环境测试或统计设计审核。一个方法的不同主流用法也可能有不同前提。

候选状态：`candidate`（文献候选）、`needs_information`（缺条件）、`incompatible`（现有条件冲突）。可用性另记 `not_matched_in_library` 或 `matching_source_in_library`。所有咨询结果的 `execution_status` 为 `not_run`；咨询本身不构建镜像、不运行算法、不转换数据。

## 模型、隐私与预算

- 智能对话发送用户文字、最近6轮文本、文件结构摘要及检索到的文献条目给已配置模型。文件摘要包括 shape、layer 名、稀疏性、非负/整数检查、元数据列名、obsm 名和明确的语义声明；不发送矩阵数值或对象 ID 列表。用户自己在文字/元数据名称中写入的信息仍会随这些字段发送。
- 原始文件、咨询、模型请求/响应和结果保存在本机状态目录；不要公开其中的私有数据。API Key 沿用原凭据库，不写入咨询、模型 prompt、镜像或全局环境。
- 每轮最多2次模型调用，每次最长180秒、prompt最多100000字符；兼容 API 发送最多5000输出 tokens 的限制。Codex 路径使用响应 schema 的字符串/数组长度约束，不宣称 CLI 施加了 token 硬上限。原设置更小时沿用较小预算。并发2轮、队列总数最多4轮。可获得的 token 使用量、实际限制和耗时落盘；没有可核实价格时费用为 null。
- 模型故障会明确显示降级为“本地目录匹配”，保留规则筛查结果。本地模式不调用大模型，但只是关键词和规则检索，复杂问答能力有限。
- 关闭网页不会取消后台咨询；重启服务将未完成轮次标为 interrupted，不自动重复扣费。当前没有单轮取消按钮。
- 这是既有本地单用户工作台的一部分，沿用 loopback、认证和跨站请求限制。未增加公网多用户部署。

## API 与 Codex/MCP

以下接口均需现有会话或 bearer 令牌，不在文档中复制连接令牌。

| 操作 | 接口 |
| --- | --- |
| 目录快照与类别 | `GET /api/advisor/catalog` |
| 最近咨询 | `GET /api/advisor/conversations` |
| 新咨询 | `POST /api/advisor/conversations`，`{"title":"我的数据"}` |
| 发送/追问 | `POST /api/advisor/conversations/{id}/messages` |
| 查询结果 | `GET /api/advisor/conversations/{id}` |
| 生成封装草稿 | `POST /api/advisor/conversations/{id}/handoff/{method_id}` |

发送消息示例（request_id 每个新消息唯一，重试同一消息复用）：

```json
{
  "message": "比较DESeq2与edgeR需要什么数据？",
  "mode": "llm",
  "profile": {
    "domains": ["bulk_rna"],
    "representation": "raw_counts",
    "biological_replicates": "yes",
    "comparison": "condition",
    "device": "cpu",
    "offline": "yes"
  },
  "upload_ids": [],
  "request_id": "ba6f32098e4c4c5694e044167a39a85b"
}
```

POST 返回 queued 和 turn_id，客户端随后轮询咨询。轮次状态分别为 queued、running、completed、failed、interrupted。`completed` 表示咨询完成，不表示分析执行。

MCP 新增 `recommendation_catalog`、`consult_methods`、`consultation_details`、`recommendation_package_draft`。现有 Codex MCP 进程需重连才能发现新工具。VS Code 的现有“打开工作台”入口也可访问本模块，不需要第二套后端。

## 更新与复验

```powershell
.\.venv\Scripts\python.exe scripts/import_method_knowledge.py
.\.venv\Scripts\python.exe -m pytest evaluation/tests/test_advisor.py -q
# 以下脚本连接真实本地工作台，并使用已配置模型，消耗模型额度：
node evaluation/ui/advisor-live.cjs
```

研究资料导入保存源文件 SHA256，分发 wheel 自带快照，不依赖研究目录或开发机绝对路径。刷新目录应重新检查方法身份、软件元数据及推荐规则。验证证据见 `artifacts/advisor-acceptance.json`。

本轮验收是产品功能、条件筛查及真实模型连通性；尚未完成独立专家标注的推荐质量评测。论文实验仍需固定留出问题/数据画像，独立标注相关方法与禁止推荐的条件，比较纯模型、纯关键词检索、目录+语义筛查的准确率、错误适用声明率、追问完整度和耗时，并报告全部失败。不能把464个文献记录写成464个已运行/验证的方法。

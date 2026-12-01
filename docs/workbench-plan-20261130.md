# BioPack 研究项目工作台：设计与实施

## 当前能力与缺口

当前工作树为0.8.3；已交付0.8.4rc16是独立冻结候选。现有FastAPI/REST、MCP、SQLite任务库、独立worker、方法库、版本清单、输入检查、Docker/SIF和来源检索继续使用。既有队列在服务重启后把运行中任务标为interrupted，不自动重跑。当前缺少跨步骤的研究项目、版本化会话上下文、统一工具调用幂等和项目范围的经验依据。旧网页及用户状态不替换。

## 参考实现核查

只借鉴设计，未执行参考项目安装或科研代码。参考提交为`f4d4ae14037d77839953a92dc0becc26852b8a5f`。

- [paths.ts](https://github.com/TytopiaAI/singularity-research-agent/blob/f4d4ae14037d77839953a92dc0becc26852b8a5f/src/main/paths.ts)分离workspace、database、artifacts、logs、config。
- [knowledge-store.ts](https://github.com/TytopiaAI/singularity-research-agent/blob/f4d4ae14037d77839953a92dc0becc26852b8a5f/src/main/knowledge-store.ts)实际建立research_projects、project_workflows、project_entries、project_materials表。
- [harness-api.ts](https://github.com/TytopiaAI/singularity-research-agent/blob/f4d4ae14037d77839953a92dc0becc26852b8a5f/src/main/harness-api.ts)通过session/create、session/prompt、session/cancel操作会话，恢复时按sessionId及throughSeq分页读取事件。它依赖Harness服务，不能只移植界面就声称获得了持久会话。
- [工具扩展](https://github.com/TytopiaAI/singularity-research-agent/blob/f4d4ae14037d77839953a92dc0becc26852b8a5f/packages/harness-extension/index.js)使用defineTool注册工具，检查记录ID、提交状态及结果结构。BioPack借鉴这种明确工具边界，不引入其写作、日程或发现功能。
- Electron是其真实桌面外壳；harness-runtime管理子进程并有stop方法。BioPack改用独立持久后台，桌面退出不向后台发送退出或取消命令。

源码审阅快照及SHA256位于本轮artifacts，网络git克隆失败后改为固定提交的GitHub API/raw只读获取。没有读取第三方个人配置。

## 推荐架构

网页/Electron/CLI/MCP → 工作台REST工具 → 项目记录库与工具调用日志 → 原JobQueue/worker → 原来源发现、接口匹配、适配、运行时和验证器。

项目表和不可变版本记录添加到既有SQLite，不删除或重写jobs、uploads和方法历史。每个会话属于一个项目。材料和上下文使用记录ID＋版本引用，明确用户要求、来源证据、Agent推断、带依据的执行事实。项目范围检查覆盖引用、输入、任务、日志和导出；不是多用户权限系统。

工具调用以项目/会话/客户端请求ID为唯一键，校验请求内容摘要。长工具在同一数据库事务中预留任务ID和调用关系后进入既有任务链。重连只读取状态；服务重启使不确定的前置调用中断，用户显式新建尝试才能重做。前置检查和取消竞争不得使已取消任务重新入队。

经验只保存实际尝试的结果、版本、运行平台、输入前提及依据摘要。筛选结果始终是待重新验证的候选；既有环境匹配继续由原环境索引负责。不会把历史通过当作新输入通过。

## 分阶段清单

1. 持久项目、版本材料、会话、上下文及工具调用；先验证跨项目隔离、并发幂等和恢复。
2. 连接来源检索/发现、方法搜索/选择、输入检查、环境候选、封装、日志、取消、分析、结果导出；规划模型只提出工具建议，执行仍由受约束工具完成。
3. 网页最小闭环：导入来源和请求 → 选定方法/版本 → 输入检查 → 复用或封装 → 查询/重连 → 实际容器分析 → 导出及经验记录。真实容器结果单独记录，不加入GPB覆盖或成功率。
4. Electron薄客户端复用同一网页和认证服务。Node集成关闭、上下文隔离开启，只允许本机服务；后台使用现有启动命令独立运行。先交付可运行源码客户端，不承诺未构建的签名安装包。
5. 独立安装、回归、目录检查、真实界面截图和分层验收。保留全部失败；生产状态、论文与冻结实验不改写。

不迁移到DeepSeek Harness。Tauri可减小安装体积，但增加Rust/平台WebView构建链；本轮Electron薄壳更容易复用现有前端和本机REST，代价是较大的运行时体积。

# BioPack 0.8.4rc15 工程候选

此版本补充WSL构建目录故障诊断。当控制端目录存在、Docker却报告同一个WSL上下文目录不存在时，保存只读路径检查结果并标记宿主故障，停止无效的方法代码修复。普通依赖安装错误仍按原修复流程处理；多功能共享镜像的构建使用同一判断。

946项软件检查通过，2项既有检查跳过；独立wheel安装、目录检查和18个文件例证通过。真实Docker检查验证了含空格Windows路径的构建和非root、断网容器执行；它是工程检查，不计作生物学方法分析。首次检查脚本把本地image ID直接放在Dockerfile的FROM中而失败，修正为校验过的本地标签后通过，原失败保留。

源码、wheel、启动器与校验索引在 `D:/BioPack/gpb-capability-study-20261130/candidate-source-03/`，1,273个公共源文件逐项校验通过：

- 源码ZIP SHA256：`5e4a2cff20bed5aa21800bf7faacafc7182891a59dd9ed4502a3e44b3bdec2e5`。
- wheel SHA256：`790f2b71b8404dc0e5c01befefba973a05efdd00aaaa054b396c9bf7a174e146`。
- 工程验收：`artifacts/gpb-capability-execution-20261130/rc15-release-check-01/acceptance.json`。
- 实际Docker检查：`artifacts/gpb-capability-execution-20261130/rc15-runtime-check-02/report.json`。

安装和隔离网页预览见[使用说明](capability-quickstart-20261130.md)。现有生产网页、任务数据库和用户结果未替换，仍为0.8.3。源码包不含个人凭据、连接令牌、虚拟环境或任务数据库。

科学实验继续使用各自冻结的控制端和方法镜像，rc10/rc13/rc14均未修改。当前方法能力检查点为13/14，WNN及历史论文镜像补验尚待终态；工程检查不改变这一状态。目录95个profile仍为draft，0个完整validated。最终能力与论文结果以[实验记录](capability-completion-20261130.md)及后续完整验收为准。

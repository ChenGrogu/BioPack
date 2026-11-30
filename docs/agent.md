# 自动封装 Agent

用户提交 `sources.yaml`：一份或多份 PDF、GitHub 仓库或本地源码，以及可选的任务描述、目标环境和小数据验证请求。来源之间先保持独立；共享论文、依赖或实现关系必须有证据，不会自动混进一个环境。

```powershell
.\.venv\Scripts\biopack.exe package --sources examples/automatic-sources.yaml --config agent.config.example.yaml --output artifacts/my-agent-job
# 同一个任务因中断恢复；清单、目标和冻结验证器必须保持一致
.\.venv\Scripts\biopack.exe package --sources examples/automatic-sources.yaml --config agent.config.example.yaml --output artifacts/my-agent-job --resume
```

默认模型后端使用本机已登录的 Codex CLI；也支持 HTTPS OpenAI-compatible chat/completions 的 JSON Schema 响应。密钥仅从环境变量读取，不能写入源码清单、Dockerfile 或模型上下文。运行镜像不调用模型。配置示例不含凭据。调用、令牌、耗时、错误、源码证据、生成代码与修复反馈保存在任务目录；服务没有提供的金额保留 null。

流水线包括：固定源版本与文件哈希、PDF 分页文本与链接提取、代码文件索引选择、真实入口和输入输出规范匹配、环境拆分、资产下载校验、适配代码生成、独立 Docker 构建、断网执行、输入/输出验证、有限修复、Docker 归档与原生 SIF 转换。未配置验证请求时只使用输入输出规范现有正例；没有正例则阻塞交付。此时不会把 `--help` 或空输出当作分析成功。

`include` 是可选的源码取证范围提示，不是适配器。没有 include 的大型仓库由模型从固定文件索引选择最多 12 个文件；每次选择也有日志。当前解析器不会执行仓库安装脚本；生成后的安装只能在容器构建中执行。纸面声明和代码入口分别取证。只有 PDF 且未提供可解析实现时会报告缺失实现，当前版本不会把论文算法重写后冒充原方法。

每个能力默认单独镜像。环境计划比较 Python 和包版本并保留冲突原因。当前已验证的自动构建基座为 Python 3.11 加已有科学库；其他 Python/系统工具链、GPU 和无法满足的 ABI 会报告 blocked/failed，不能声称可解决任意历史环境。方法专属资产不得变成调用请求中新出现的必填 extra_args。

产物按能力保存在 `methods/<capability>/`：`bundle.json`、`image.docker.tar`、`image.sif`（转换成功时）、`assets/`、构建和测试日志。执行以下命令生成或刷新离线启动器与清单：

```bash
biopack deliver --bundle artifacts/my-agent-job/methods/CAPABILITY/bundle.json
biopack tools register --bundle artifacts/my-agent-job/methods/CAPABILITY/bundle.json
biopack run --bundle artifacts/my-agent-job/methods/CAPABILITY/bundle.json --request job.json --runtime docker --output results/method
```

新作业默认在成功交付后注册能力，之后也可使用 `biopack run --tool CAPABILITY`。注册表默认在用户目录 `.biopack/bundles.json`，可由 `BIOPACK_BUNDLE_REGISTRY` 指定；不要求安装目录可写，也不会在宿主导入生成代码。注册表只记录交付包位置，复制交付包到另一台机器后可重新注册，或直接使用包内 run.py。

将交付目录拷到 Linux 后，可使用 `python3 run.py --request job.json --output results --runtime docker`。这个脚本只依赖 Python 标准库；科学文件内容由镜像内冻结验证器检查。首次 Docker 调用会从本地归档载入精确镜像 ID，不联网拉取。SIF 文件直接使用 `--runtime apptainer` 或 `--runtime singularity`。

本机 Windows 的原生 SIF 测试通过非特权 Docker helper 提供 Linux 内核环境。外层 Docker 强制断网、CPU、内存和只读挂载；内层实际调用 Apptainer/SingularityCE 读取 SIF。记录明确标注 `native_sif_inside_nonroot_docker_helper`，不等同于独立 HPC 节点验收。Apptainer 使用 `--unsquash`；SingularityCE 的 FUSE 不可用时自动解压。没有使用 privileged 容器。

工作流只执行用户明确列出的 DAG，见 `examples/workflow.yaml`。连接只替换文件路径与哈希，不能修改尺度或伪造配对；下游输入仍需完整验证。自动选择整条科研路线不属于当前版本的承诺。

所有当前自动案例均为开发集验证。它们证明真实模型调用、生成代码、构建、执行和修复机制存在，尚不证明独立未见方法的论文成功率。生成器不能修改被冻结的接口、验证器或参考结果；参考一致性检验与接口通过分别记录。

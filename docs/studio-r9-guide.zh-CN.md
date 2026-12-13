# BioPack 简化工作台

默认英文，左下角可切换中文。主导航包含「镜像封装」「方案建议」「镜像库」「数据转换」；旧版高级工具和任务记录不再作为独立页面显示。已有项目、方法包版本和失败记录仍保存在后台。

## 启动

将 `BioPack-Web-r9.zip` 完整解压，双击 `Start-BioPack.cmd`。包内提供 Python 和 Git；Docker Linux 引擎、模型 API 和 SIF 运行时分别配置。已有工作台正在同一数据目录运行时，先等待其任务结束，再通过旧包的 `Stop-BioPack.cmd` 停止空闲服务，然后启动新包。不要删除状态目录。

首次使用在「模型设置」填写服务地址、模型名和密钥，测试后保存。密钥保存在控制端，不进入镜像或方法导出包。修改模型设置只影响新提交的请求。模型提出实现方案，构建和分析由用户点击后启动。

## 镜像封装

添加 PDF、仓库及版本，可同时上传输入数据和示例请求。用自然语言说明需要的分析、输入表示、目标平台和离线要求。点击「构建并验证」后，页面保存任务编号，展示当前步骤、失败原因和完成后的下载文件。关闭页面不会取消任务；需要停止时使用当前任务的「取消」。失败后的新尝试保留旧记录。

一个方法的常用工作流放在同一个方法条目中。标准接口负责已经定义并验证的示例工作流；其他用法可在镜像库中询问，由系统检索该镜像对应版本的文档并给出使用脚本。生成说明不等于所有功能已经执行验证。

## 方案建议与镜像库

在「方案建议」描述数据和分析目的。若推荐的方法已有镜像，直接点击「打开已有镜像」。尚未安装的方法可转入封装页面，确认来源与要求后再构建。

镜像库列表只显示方法名称、场景和功能标签。展开方法可查看软件版本、输入输出、使用代码及下载文件。「使用代码」展示 Docker、Singularity/Apptainer 和 Slurm 示例，不会启动任务。Slurm 示例需要根据集群分区、资源和运行时修改；提供模板不代表已在集群验证。

## 数据转换

1. 上传文件，或选择已经上传的数据。结构检查在独立容器中完成。
2. 选择输出格式、矩阵层、方向、ID 列及数据语义。对混合表格或自定义 R 列表，可描述哪些字段是矩阵、样本信息和特征信息，再点击「智能识别字段映射」。
3. 核对模型建议，确认 counts 的来源、目标层和元数据对应关系，再转换。模型只提出固定模板的字段映射；不会在控制端执行生成的 Python、R 或 shell 代码。
4. 下载结果及转换说明。转换后可将数据摘要带入方案建议。

| 格式 | 当前支持的对象与条件 |
|---|---|
| h5ad | 显式选择 X 或层，保留 ID、匹配层、观测/特征元数据及可支持的数值嵌入 |
| CSV / TSV | 宽矩阵或明确指定列的长表；声明矩阵方向、ID 列及数值/元数据列 |
| RDS / QS | 命名矩阵、标准矩阵与元数据列表、Seurat、SingleCellExperiment；自定义顶层列表需要字段映射 |

QS 指原始 `qs` 格式，不包括 `qs2`。文件扩展名本身不能证明内部对象符合上述结构。未命名矩阵、重复身份、数值尺度冲突和不明确的缺失值会被拒绝。图、任意 `uns`、不同特征空间的 assay 等不能静默丢弃；不支持的组件需要明确处理。转换不做归一化、批次校正或生物学身份推断。BioPack 导出的 R 对象会记录原矩阵及各层的数值存储类型，回转时检查并恢复；没有这种元数据的外部 R 矩阵保留 R 的双精度存储，不根据整数外观猜测原类型。若对象修改后已不符合记录的存储类型，转换会拒绝静默舍入。

CSV 不能单独保存完整的多层对象，因此导出附带元数据 JSON 和 `companion.h5ad`。需要无损恢复完整对象时保留这些配套文件。单独上传 CSV 只能恢复文件中实际包含的信息。

## 共享转换组件与离线方法包

将 `BioPack-Conversion-1.0.1rc2.zip` 解压到 `Start-BioPack.cmd` 同级目录，形成 `conversion-component/`，再启动空闲工作台。组件包含固定的 Python/R 转换程序、Docker 归档、原生 SIF 和 SHA256。也可以通过 `BIOPACK_CONVERSION_COMPONENT` 指向该目录。

新生成的方法交付包附带 `convert.py`、`run-formats.py`、`conversion.json` 和 `CONVERSION.md`。转换在共享且固定版本的组件中执行，科学分析在方法镜像中执行。这样不需要在每个 Python 方法镜像中重复安装 R、Seurat 和 QS。已有镜像不会被后台改写。

在 Linux 上可脱离工作台使用：

```bash
python3 convert.py inspect --input /data/counts.qs --output /results/structure.json --component /opt/biopack/conversion-component
python3 convert.py convert --input /data/counts.qs --spec /data/mapping.json --output /results/converted --component /opt/biopack/conversion-component
python3 run-formats.py --request /data/job.json --formats /data/formats.json --output /results/analysis-01 --component /opt/biopack/conversion-component
```

`formats.json` 明确指定每个接口输入的替代文件、SHA256 和转换规则。转换后的输入仍需通过原接口校验；输出转换保留原始结果。不同任务不因都使用 h5ad 就可以互换。

## Docker 与 SIF

使用已经运行的 Docker Linux 引擎；`Setup-Docker.cmd` 提供 Windows 引导，许可确认由用户完成。独立启动器为每个工作区使用自己的运行时配置，不继承控制端的环境变量。使用已有 WSL Docker 时，在该工作区的 `runtime.json` 写入 `{"wsl_distribution":"实际发行版名称"}`；工作区路径见 `connection.json` 的 `data_dir`。指定已经可用的发行版，不要重启无关发行版。原生 Docker Desktop 无需此字段。若尚未配置可用引擎，数据检查与镜像构建会失败，模型连接成功不能代替 Docker 配置。

SIF 构建需要配置转换器或 Docker helper。在 Linux 目标机器使用 SingularityCE/Apptainer；若该机器限制网络 namespace 或用户 namespace，需按管理员允许的运行方式配置。当前 helper 执行、原生 SIF 文件存在、独立 Linux/HPC 执行分别记录，不能互相替代。

## 验证记录

本轮开发证据保存在 `results/studio-upgrade-20261210/`。源码候选、模型调用、独立比较、转换、网页操作及导出分别记录。具体通过项和限制以本轮最终验收文件为准；本文是使用说明，不预先声明新的封装已经成功。

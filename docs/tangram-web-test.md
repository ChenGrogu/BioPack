# Tangram PDF 网页端到端测试（2026-11-23）

已从网页重新上传 `D:/s41592-021-01264-7.pdf`，不填写 GitHub 地址，让 Codex `gpt-6-astra` 自动追踪实现、匹配接口、生成适配器、构建并执行测试。修复一次通用 CPU 依赖选择问题后，第二个网页任务通过。

本次实现的是 **单细胞 RNA → 空间位置的细胞级概率映射**，接口为 `spatial_mapping/cell_to_location@1.0.0`。它需要两侧 h5ad counts：单细胞 RNA 和空间 RNA。一个任意 h5ad 或 PDF 本身不是分析数据。输出 `mapping.h5ad` 的行为原始细胞、列为空间位置；记录两侧 ID、概率语义、共同基因选择和预处理。

## 页面操作与结果

1. 进入工作台，上传 PDF，GitHub 留空。
2. 说明所需的细胞级映射能力，选择自动匹配接口、内置小数据、Linux CPU、离线运行、Docker + SIF。
3. 开始封装。首次构建发现 PyTorch 正在解析 CUDA 依赖，人工从页面取消。
4. 修复构建器的通用 CPU 包源策略后，点击“补充或修订后重试”，保留相同 PDF 与目标再次开始。
5. 新任务 `f9a9d24bb979460082f1915277f82e1b` 显示“通过”。页面列出镜像、固定接口、运行器、来源和完整日志。

来源自动定位到 [Tangram 官方仓库](https://github.com/broadinstitute/Tangram)，固定 commit `4c68995a418f41dc8caef567598c4d9b47781a13`；源码版本为 1.0.4。原始入口是 `tangram.pp_adatas` 和 `tangram.map_cells_to_space(mode="cells", device="cpu")`。生成适配器没有人工修改，安装后的全部 Tangram Python 文件与捕获的源码逐文件一致。

首次任务 `039896d457fb427d945ee5966e089658` 的取消、日志和人工修复均保留。修复采用 [PyTorch 官方 CPU wheel 来源](https://pytorch.org/get-started/previous-versions/)，并在安装后检查 CPU 变体及意外 GPU 依赖。第二次构建实际安装 `torch 2.7.1+cpu`。没有修改原方法、接口或验收容差。

## 已实际验证的范围

| 检查 | 结果与范围 |
|---|---|
| 自动来源识别、匹配、适配生成 | 通过；第二次任务 3 次真实 gpt-6-astra 响应 |
| Docker 构建及归档 | 通过；578.4 MiB |
| 原生 SIF 转换 | 通过；549.8 MiB |
| Docker 实际分析 | 两个不同的合成 counts 输入通过 |
| Apptainer 1.5.5 | 同一组两个请求实际运行通过，与 Docker 数值一致 |
| SingularityCE 4.6.0 | 同一组两个请求实际运行通过，与 Docker 数值一致 |
| 独立直接调用原方法 | 两例通过；最大绝对误差均为 5.960464477539063e-08 |
| 独立交付运行器 `run.py` | Docker 实际执行通过；篡改输入校验值被拒绝 |
| 回归 | 171 passed、1 skipped；跳过项不计为通过 |

小数据输出分别为 8×9 和 9×10 的映射矩阵，随机种子 1、2，训练各 10 epochs。提前冻结的原方法参考脚本不用待测适配器，容差为 atol=1e-5、rtol=1e-4。输入字节和请求校验值在跨运行时测试中保持相同；这是同一方法的跨运行时验证，不是两个算法的替换验收。

SIF 执行发生在 Windows Docker 提供的非特权 Linux helper 内，未在裸机/HPC 验证。上述数据全部为合成数据，尚未验证真实空间数据、生物学准确性、论文结果或完整规模性能。聚类约束模式、邻域扩展、表达投影和绘图不属于本次范围。接口仍为 draft，不因一个方法通过就升级为 validated。

## 使用镜像

本地交付目录：

```text
E:/paper2container/artifacts/web-console/jobs/f9a9d24bb979460082f1915277f82e1b/output/methods/tangram_cell_to_location/
```

在该目录打开终端，Windows 本机已验证的独立运行器示例：

```powershell
E:\paper2container\.venv\Scripts\python.exe run.py --request validation-inputs/case1.json --output E:/paper2container/results/tangram-demo --runtime docker
```

输出目录需不存在或为空。离线 Linux 将 `bundle.json`、`interface.json`、`run.py`、镜像文件及自己的请求和输入一起复制；如要复跑测试，再复制 `validation-inputs/`。需要 Python 3.11+ 标准库与选定运行时，无需模型凭据或 pip 联网安装。

```bash
python3 run.py --request validation-inputs/case1.json --output /results/tangram-docker --runtime docker
python3 run.py --request validation-inputs/case1.json --output /results/tangram-apptainer --runtime apptainer
python3 run.py --request validation-inputs/case1.json --output /results/tangram-singularity --runtime singularity
```

运行器首次使用 Docker 时可从本地归档加载；SIF 运行要求目标系统支持声明的隔离和资源限制。分析阶段断网、非 root，输入只读。构建阶段下载依赖不属于离线分析阶段。

网页任务文件列表可下载运行器和镜像。初次测试时存在动态小数据未关联镜像库的缺口，已在同日后续工作台改造中修复：镜像库“运行方法”可选择该交付包已验证的小数据，“交付文件”列出两个请求及四个 h5ad 输入；实际页面运行与下载校验已通过，见 [镜像库改造说明](workspace-library.md) 和 [独立验收记录](../artifacts/library-ui-review/acceptance.json)。本地目录或 [小数据压缩包](../artifacts/tangram-web-e2e/tangram-validation-inputs.zip) 也可用于上述命令。初次验收快照保留原始状态。

## 证据与实验解释

- [综合验收记录](../artifacts/tangram-web-e2e/acceptance.json)
- [独立原方法和 SIF 实际执行](../artifacts/tangram-web-e2e/independent-verification/acceptance.json)
- [人工介入记录](../artifacts/tangram-web-e2e/interventions.json)
- [最终页面截图](../artifacts/tangram-web-e2e/result.jpg)

最初生成的 `bundle.json` / `state.json` 保留当时状态，其中的 fidelity 和 SIF 执行为 `not_run`；之后补跑的独立证据单独保存在 `evidence/` 和本轮综合记录中，不篡改历史。两次尝试合计 6 次真实模型响应，保留已采集 token 用量，货币成本未采集。人工改进发生在两次任务之间，因此这是开发验证，不能作为冻结 Agent 后无人干预的论文留出成功案例。

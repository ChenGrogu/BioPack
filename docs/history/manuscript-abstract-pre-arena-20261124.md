# 摘要草稿

状态：**工程描述稿，未加入正式评测结果，不是可直接投稿的最终摘要。** 数字、成功率、比较优势和公开资源地址均需在正式实验后据实补充。

## 中文

组学分析方法通常以论文和软件仓库发布，但将其用于新的数据仍需要研究者处理依赖安装、软件版本、输入格式和调用方式的差异。我们开发了 BioPack，一个将论文及代码中的分析方法封装为可移植容器的工具。BioPack 结合方法知识库与固定版本的来源检索，定位实际分析入口，将主要用法映射到明确的输入输出规范，并生成适配程序。系统检查数据内容和分析前提，通过小数据运行提供修复反馈，记录来源、依赖、资产和验证结果。相容用法可以共享镜像，已核验的环境可用于后续封装；交付后的分析通过固定程序运行，无需调用大模型。用户可通过网页配置任务、咨询适用方法、调整接口，并获取 Docker 和 Singularity 镜像及使用说明。BioPack 为单细胞、空间及 bulk RNA/ATAC 方法提供统一的封装与调用流程，旨在降低已发表方法的使用成本，并使环境、接口和运行结果的验证过程可以检查和追溯。

## English

Omics methods are commonly distributed through publications and software repositories, but applying them to new data still requires resolving dependencies, software versions, input representations, and invocation conventions. We developed BioPack to package methods from papers and repositories into portable containers. BioPack combines a method knowledge base with version-specific source retrieval to locate executable entry points, map documented workflows to explicit input and output specifications, and generate adapters. It checks data content and analytical prerequisites, uses small-data execution to guide bounded repairs, and records sources, dependencies, assets, and validation outcomes. Compatible workflows can share an image, and verified environments can be reused for subsequent packaging. Delivered analyses run as fixed programs without further language-model calls. A web interface supports method consultation, task configuration, interface customization, and delivery of Docker and Singularity images with usage instructions. BioPack provides a common packaging and invocation workflow for single-cell, spatial, and bulk RNA/ATAC methods, aiming to reduce the practical effort of using published software while making environment, interface, and execution checks inspectable.

正式摘要应在最后两句之前加入一至两句实测结果：方法与任务分母、同请求替换、原方法一致性和必要的失败范围。不要把回归测试数量或知识库条目数写成方法封装成功率。

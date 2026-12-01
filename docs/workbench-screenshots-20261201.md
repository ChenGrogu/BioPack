# BioPack 合并工作台：真实界面截图

2026-12-01，0.8.5.dev5。截图来自本地安装版的真实浏览器和 Electron 客户端，采用白色背景和项目已有 BioPack Logo。页面展示公开数据与已交付方法；没有制作模拟运行结果。完整验证及失败记录见[版本说明](release-0.8.5.dev5.md)。

## 研究项目工作台

项目关联论文、输入、固定方法、对话和原队列中的任务。图中结果来自实际 edgeR 容器执行。

![研究项目工作台](assets/screenshots/workbench-20261201/workbench.png)

## 原有封装与方法库

原入口保留，新增项目层没有替换旧功能。方法库为本机已登记的示例环境，源码仓库不包含大型镜像文件。

![论文与仓库封装](assets/screenshots/workbench-20261201/source-packaging.png)

![方法与镜像库](assets/screenshots/workbench-20261201/method-library.png)

## 数据准备与方法顾问

数据页面实际处理 GSE290979 的 31 × 19,417 矩阵。方法顾问截图使用本地目录检索；推荐结果不代表所有候选都已完成容器验收。

![数据工作区](assets/screenshots/workbench-20261201/data-workspace.png)

![方法顾问](assets/screenshots/workbench-20261201/method-advisor.png)

## 桌面和编辑器入口

桌面客户端连接同一独立 Python 后台。此次实际关闭客户端时任务仍在运行，后台随后完成，重开没有重复提交。

![Electron 桌面客户端](assets/screenshots/workbench-20261201/desktop.png)

![编辑器接入](assets/screenshots/workbench-20261201/editor-integration.png)

[390px 移动布局截图](assets/screenshots/workbench-20261201/mobile.png)。截图的原始文件校验值列于机器验收记录。

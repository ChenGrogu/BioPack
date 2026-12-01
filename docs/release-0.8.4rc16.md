# BioPack 0.8.4rc16 工程候选

本版本在更新默认方法列表之前检查软件清单和环境登记。无效清单被拒绝时，原来的默认方法与历史列表保持不变。修复针对本轮离线包整理时实际发现的问题；不改动科学算法、方法镜像、冻结接口或实验比较器。

949项软件检查通过：默认回归937项，来源定位与运行目录补充检查12项；另有2项既有跳过。新增三项检查在旧版本上重现两种失败登记覆盖列表的问题，在新版本中全部通过。独立wheel的目录检查、18个文件例证及两份真实方法包的隔离登记通过；故意提供无效清单时，默认方法列表的字节保持不变。

第一次独立安装在D盘创建虚拟环境后，Windows拒绝执行其中的解释器。这次失败保留；相同wheel在C盘新的独立环境中安装并通过检查。没有修改系统安全设置或清理旧环境。Docker路径、构建与断网非root执行证据继承rc15：对应运行代码字节未变，没有把登记检查记作新的容器科学分析。

交付目录为 `D:/BioPack/gpb-capability-study-20261130/candidate-source-04/`，含1,274个公共源文件的校验快照、wheel、安装说明与验收记录：

- 源码ZIP：`biopack-0.8.4rc16-source.zip`，SHA256 `4702c404e2492d77f8f31874bc90065dfb78baec752020d82b0f4fc530f27ae7`。
- wheel：`biopack_rna_atac-0.8.4rc16-py3-none-any.whl`，SHA256 `36fddaa2d6f00d6d33f4b873e9ce2594d235728d0df2be065f3057311d7ac8ad`。
- 工程验收：`artifacts/gpb-capability-execution-20261130/rc16-release-check-01/acceptance.json`。
- 独立安装：`artifacts/gpb-capability-execution-20261130/rc16-install-check-02/independent-install.json`。

安装与隔离网页预览见[使用说明](capability-quickstart-20261130.md)。本次未替换现有0.8.3网页、任务数据库或用户结果。源码包排除了凭据、连接令牌、虚拟环境与任务数据库。登记修复不等于跨多个数据库的一般事务保证。

方法分析仍按各自冻结的rc10/rc13/rc14记录验收；科学状态见[实验记录](capability-completion-20261130.md)。目录仍为95个draft profile、37个含输入规则、0个完整validated；软件检查数量不等于方法支持数量。

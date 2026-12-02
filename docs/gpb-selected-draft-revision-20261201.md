# 用户指定底稿与图1修订

后续更新：图1保持本记录的修订终态。图3现已改成六面板案例图，原程序一致性移至补充图S1；稿件和完整ZIP已随之更新，见[案例修订记录](gpb-figure3-case-review-20261201.md)。下列完整ZIP校验值属于图3修订前版本，该版本已保存在 `D:/BioPack/gpb-figure3-case-revision-20261201/previous/`，不能用于校验当前ZIP。

当前稿件以 `manuscript/gpb-application-note-20261201-draft/BioPack_GPB_draft_package.zip` 为底稿，另存到 `manuscript/gpb-application-note-20261201-original-revised/`。原始ZIP未修改，SHA256为 `5825170cdd3b819772ed5d2631797ee966db26db9173173b8ce8cbd945117c44`。

图1保留原插画、图标、箭头和布局，撤回方格重排版。针对用户指出的文字过大和重叠，逐区调整字号、位置、换行及少量简写。在183mm宽度下，主要标签约7.5pt，最小文字7.0024pt，字体Arial。文字相互重叠检查及27个指定区域的边界检查通过；完整图和900像素预览已目视核对。SVG保留可编辑文字，另附PDF、PNG与600dpi TIFF。

原始插画嵌入图仍为1752×897像素，在183mm宽度下约243dpi。提高导出分辨率不会补充原插画细节，该限制保留在图源记录与补充方法中。此前方格图及生成脚本归档于 `D:/BioPack/gpb-original-figure1-revision-20261201/superseded-box-figure/`。

稿件保留选定版本的结构、180词摘要、21篇参考文献和Word连续行号。图2沿用dev9英文界面对同一dev8真实任务的截图；图3保持既有完整数据及独立原程序比较。本次不执行科学分析，不增加成功次数，不修改原科学验收条件。Supplementary Data S1内17份科学数据、原程序比较和尝试文件与选定底稿逐字节一致。

完整交付包：`manuscript/gpb-application-note-20261201-original-revised/BioPack_GPB_selected_draft_revised.zip`，SHA256 `28cc64eef20c433c35a4fb853187e9e3b2811738b5c351f3ace9716bd06befa4`。64个文件的逐项校验记录在包内 `SHA256.json`。具体图稿检查与Word/PDF页检查位于该目录的 `qa/`。

0.8.5.dev9源码和wheel冻结包保持不变；其中此前的图稿记录属于历史交付。此文及CURRENT.md指定当前论文版本。作者、单位、资助、利益冲突、许可证及永久归档标识仍待作者填写；没有自动投稿。

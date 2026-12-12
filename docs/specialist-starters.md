# Stage 5 starter packages
Three candidates: historical IHC nuclear positivity (same segmentation and HED extraction, explicit fixed DAB threshold); BODIPY droplet count/area and raw intensity; IHC DAB area and HED optical-density-like proxies. Build with python specialist_packages.py KIND output.zip. Required null parameters in templates must be determined from blinded calibration before use. No per-field threshold fitting; freeze a single parameter set within a study. All inputs RGB8; no silent 16-bit conversion, scale calibration, cell-specific denominator or background correction. Nuclear mask shows positive nuclei only; negative nuclei are retained in objects.csv. BODIPY area percentage uses whole field; not percentage per cell. HED OD proxies are not calibrated absolute optical density. IHC DAB tissue denominator is an intensity proxy; review against tissue ROI. No biological accuracy certification. Synthetic fixtures only. Historical IHC original script retained unchanged. Packages imported into external quarantine and executed only through explicit Docker trial, never auto-promoted.
桌面入口：算法中心 → 外部专项源码审核 → 生成专项候选包（保存并登记）。选择隔离试运行时，只有与内置候选源码哈希一致的包才自动显示参数模板；必填null需要人工填写校准数值。BODIPY的合成图用两个已知面积颗粒及一个噪声点，验证计数/面积/积分强度并在Docker中冻结复用；真实荧光及IHC验证仍待完成。
## 荧光专项第二批
通用MFI与Filipin共享经指定通道的原始强度计算，但使用独立算法包及适用范围。分别提供全视野与阈值阳性区域MFI，背景采用固定值有符号相减，不逐图自动调整。Filipin不能从同一蓝色通道中分离DAPI，不等于绝对胆固醇浓度。组织双标支持A/B面积、交集、交集/A与交集/B、B在A阳性区域MFI及反向指标；输出Mask为交集。可用于ETV4/SFTPC、IBA1/CD68等的像素区域关联初筛，但不能称为SFTPC+细胞ETV4阳性率、CD68在小胶质细胞内部的体积或分子共定位。需进一步独立细胞实例分割和人工验证。仅合成图测试。

桌面专项包使用中文参数表单（仅精确匹配仓库源码哈希），必填阈值/背景留空，冻结版本直接复用已存参数。其他外部算法仍使用JSON。完成运行后可点击查看分析结果，按视野并排显示原图/轮廓及指标，校验原图和overlay哈希。尚未合并到主工作台，仍需实际桌面验收。
## 自噬与形态专项第三批
LC3以红色斑点为锚，绿色重叠达到预设比例归入双阳性类；低重叠归入red-only-classified，未匹配绿斑单列QC。默认不把斑点解释为已证实的自噬体/自噬溶酶体，也不由单时点推断通量。线粒体输出二维连通区域及骨架，端点为度1像素，分叉为度≥3相邻像素簇；骨架长度按水平/垂直1、对角√2累计，去除正交路径的对角捷径。连通区域不是线粒体个数。小胶质形态要求人工单细胞完整ROI，拒绝多连通组件和接触边界；粘连细胞仍须人工排除。骨架含胞体，不能直接称突起总长度，不提供Sholl或活化分类。均为RGB8二维候选，像素单位，真实图像验证待完成。当前外部协议仅二值Mask，LC3输出红斑Mask、形态输出前景Mask，尚无分类彩色图或骨架独立导出。

## 核种子逐细胞双标候选
独立DAPI、细胞标记A及目标B通道。核分割及有限核周最近核分配，A由核周阳性像素占比分类，B由选定核或核周区域平均强度分类。排除边缘核及面积不合格核；所有核参与最近核分配以避免把排除核的区域借给邻居。输出A阳性候选数、A/B双阳性候选数及比例、逐候选B MFI、双阳性核Mask。不是完整细胞分割，不适用于无独立核通道或复杂细胞突起内定位；独立逐细胞人工标注验证待完成。

## 统一主工作台（本地候选）
主窗口实验列表直接选择10种仓库自带专项候选；首次校准中文参数，预分析与批量复用本次会话参数；可重新校准，旧结果清除但磁盘数据保留。固定模块白名单，不执行导入源码或按用户输入动态导入。直接本地CPU运行，不需要Docker。统一原图/Mask浏览、结果表、独立CSV及单视野AI复核ZIP，保存实际源码、参数、环境及结果哈希。外部算法继续隔离；本地专项尚未接入永久冻结、项目锁定或人工精修，不能误用旧内置项目锁。当前只支持RGB8候选，4MP上限；未完成真实准确性验证。

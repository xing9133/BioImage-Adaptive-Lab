# Stage 5.8 独立参考验证（本地专项自动结果）
适用十种安装专项。先完成一次批量自动运行，记录原图哈希及参数。命令：
- python specialist_validation.py template RUN draft.json --role holdout
- 独立标注者根据原图而不是预测轮廓，在draft.json所在目录创建指定编号目录与二值PNG(0/255)及对象中心CSV(x,y)。填写reviewer、protocol、independent_of_predictions；留出集另外声明held_out_from_tuning，含对象点的实验预设point_tolerance_px。不要上传未公开实验原图到公共仓库。
- python specialist_validation.py seal draft.json sealed.json
- 准备sources.json（编号到本地原图路径的JSON对象），python specialist_validation.py score RUN sources.json sealed.json OUTPUT
校验完整自动运行、图像身份、参考哈希；单视野Dice/IoU/precision/recall/面积误差，按适用定义计算一对一对象点匹配、F1、计数误差及视野均值。双标比较独立A/B区域及交集；LC3比较红绿区域/中心及双阳性中心；IHC核阳性比较全核及阳性核；逐细胞双标比较A阳性及双阳性候选中心/双阳性核。仅为候选检测评估，不证明强度、完整细胞边界、分支拓扑、自噬通量、逐细胞配对准确性；留出独立性由标注者声明，不自动认证。参考标准不可来自待测算法的自动Mask或其修正版。空分母输出缺失，不自动记100%。合成测试不代表真实准确率。

## 桌面入口
主工作台完整成功批量结果→独立验证。准备标注目录生成编号子目录、清单和本地原图路径映射，不复制预测、轮廓或原图。使用独立标注工具完成PNG/CSV后，填写来源、规则、独立性与留出声明，封存并评分（工作线程）。也可读取已封存参考。点容差默认未设置；必须预先指定。不能把人工精修版当参考。标注目录仍包含本地路径，不能直接公开。此窗口不提供内置盲法绘制器，需外部标注工具。

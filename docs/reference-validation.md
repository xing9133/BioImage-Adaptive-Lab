# 人工参考集验证（Stage 4.2）
此功能是研究用途参考集评分，并非自动准确性认证。先盲法制定标注规则，独立标注，再比较。校准集与保留验证集应按实验/样本分离，不能通过同一图片反复调参后宣称独立验证。
1. 运行新版新旧算法对照，保留 comparison.json 及两个试运行目录。
2. python validation.py template PACKAGE_ID comparison.json draft.json --role holdout
3. 按模板相对路径保存独立人工标注：核质比为同尺寸0/255核与胞质PNG；Transwell为阳性区域PNG和含x,y列的点CSV（空标注可仅保留表头）。填写reviewer、protocol、independent_of_predictions（仅实际独立时为true），事先确定点匹配容差。
4. python validation.py seal draft.json sealed.json （在同一个标注目录保存）
5. python validation.py score PACKAGE_ID comparison.json sealed.json OUTPUT
结果包括逐视野Dice、IoU、Precision、Recall、面积偏差；Transwell另有一对一计数匹配TP/FP/FN/F1及数量偏差。双空区域指标缺失。核质比只验证核与胞质区域重合，暂不验证单细胞配对和核质比数值误差。标注独立性和保留集是否用于调参需要人工确认，软件不能自动证明。不会根据评分自动冻结或替换算法。对照结果新增Mask/对象文件SHA256，旧报告须重跑。全部本地执行，不提交科研数据。桌面入口：AI算法改进 → 完成新旧对照 → 人工标注验证。可导出清单，指定标注目录和审核信息，后台线程封存并评分，保存独立报告。CLI仍可使用。

# 自定义算法安全重算第一阶段
仅V2冻结且无逐对象输出的汇总算法。独立JSON规则绑定freeze_id及source_sha256，显式primary_layer与metrics；每个指标必须与声明单位完全一致。可信本地操作：area_px2(px2)、instance_count(count)、area_percent(%)、overlap_px2(px2)、overlap_percent(%；交集/第一层前景)、mean_intensity(gray；指定RGB通道，原始强度)、integrated_intensity(gray*px2)。均以原图像素及独立标签计算，空均值或空分母为null。不能解释任意表达式或每细胞归属、背景校正、分类、逐对象记录。首先重算自动值并验证主Mask完全一致；失败禁止编辑。该核验不能证明语义正确，需审核规则及独立参考。笔刷只修改选定层，实例保持四连通且不覆盖其他ID；保存独立修正版，原自动输出不改。当前不自动合并修正版与汇总导出，暂以独立summary.csv和审计查看。
主工作台选中成功V2视野→人工精修→选择规则JSON→选择层/实例→补画或擦除→查看即时汇总→填写理由→保存。当前仅独立修正版目录输出，不改变主表或普通导出。规则示例：{"schema":1,"freeze_id":"实际冻结ID","source_sha256":"实际源码哈希","primary_layer":"red","metrics":{"area":{"op":"area_px2","layer":"red"}}}。
独立参考验证：V2完整成功的批量结果→独立验证，按层准备0/255 PNG；实例层另需x,y中心点CSV。JSON声明及封存哈希，逐层计算Dice、IoU、面积误差与实例点F1/计数误差。留出集拒绝冻结记录中校准图像哈希；不能证明患者级独立性或复杂指标准确性。参考标注需要外部工具。
## 最终版本选择
主工作台导出→逐视野选择自动或人工修正版（默认自动）。重新核对冻结身份、父运行、输入与输出哈希、规则、原自动结果与修正版数值，拒绝不同规则混用。CSV保存automatic_metric_*、选定metric_*、来源与审计哈希。修正目录独立保留，主界面仍显示自动结果；普通AI复核入口仍导出自动版本。
## 对象表重算规则2
规则schema=2，额外objects:{layer:实例层名称,columns:{用户列名:{op:area_px2/centroid_x/centroid_y/mean_intensity/integrated_intensity/overlap_px2/overlap_percent,...}}}，强度需channel，重叠需other。固定id为原实例ID；每个非零ID对应一行，四连通。重算前严格核对原对象表列、ID、所有数值及汇总；不匹配不开放。保存objects.csv及哈希，选择导出保留对象文件哈希和原对象哈希。跨层对象归属及复杂分类尚不支持，任意代码不进入主机。
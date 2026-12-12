# Stage 7.2 公开验证数据源筛选
## IHC
固定LyNSeC原始来源 https://zenodo.org/records/8065174 ，使用已记录的公开再编码版本。开发集实际运行12图；另外12图预留，患者/切片级独立性未知。见docs/ihc-candidate-development.md。
## 脂滴/线粒体
候选 Shimasaki et al., 2024, J-STAGE Data, DOI 10.51021/data.csf.26377540 (https://doi.org/10.51021/data.csf.26377540)，许可CC BY 4.0；数据页显示全部下载13.65 GB，含相差、荧光、参考Mask及预测Mask。对应论文 https://pmc.ncbi.nlm.nih.gov/articles/PMC11930775/ ，其参考Mask由预处理荧光及人工训练的ilastik分类器得到，而非独立逐对象人工真值。若能单独获取小文件，需明确荧光染料、位深、原图/参考配对、参考生成方法及许可，并仅用于适用的区域一致性评价；不能直接证明BODIPY实例计数或组织脂滴准确率，不把模型预测当真值。当前未下载、未评分，不自动下载13.65GB全部归档。其他验证图像须继续筛选，不使用公开论文压缩插图冒充原始图像。
## 规则
数据源及授权先核对；原始位深不擅自降低，不能满足RGB8输入则显式标注当前接口不兼容。病例/动物/切片级划分优先。开发与留出独立；不根据预期组间效应修改参数。仓库只提交脚本、来源和报告，未发表实验图不入公开GitHub。

## 新筛选的脂滴候选来源（未运行）
Bombrun et al. DOI 10.1002/cyto.a.23265：BODIPY脂肪细胞图，论文链接 https://onlinelibrary.wiley.com/doi/full/10.1002/cyto.a.23265 ，提供样例代码与图像仓库，但论文明确无可靠脂滴分割真值；需进一步核实数据许可、原始图格式，不能直接做独立准确率。Long et al. 2026 DOI 10.21769/BioProtoc.5626 (https://pmc.ncbi.nlm.nih.gov/articles/PMC12976879/) 展示iPSC小胶质细胞BODIPY和WEKA区域分割；公开补充示例数据主要为过氧化物酶体，未证实有对应小胶质脂滴原图与独立实例标注。两者仅候选来源，不计入真实图像测试。
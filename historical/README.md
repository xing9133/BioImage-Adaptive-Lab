# 历史算法待验证区

## IHC nuclear-positive quantification

从历史文件库恢复的完整 Python 脚本，适用于 DAB / hematoxylin 核阳性率候选分析（Ki-67、8-OHdG、PCNA 等）。

- 灰度反相、Gaussian σ=1、Otsu 与 75% 分位数联合筛选。
- 距离变换、Watershed 分离核候选对象。
- 默认核面积 20–700 px²，峰间距 4 px，最大偏心率 0.98。
- HED 颜色解卷积后测量核内 DAB 指标。
- 支持 pooled Otsu、pooled percentile、手动阳性阈值；原脚本输出阳性率和轮廓图。
- 这不是当前 H-score 算法；H-score 是核周 DAB 强度分类，而本脚本是核内 DAB 阳性比例。

保留原始代码用于复现研究。未接入正式运行引擎，也未做本项目真实图像回归。原读取函数会将非 uint8 数据裁剪至 255，并接受灰度图；必须改为严格校验 RGB 8-bit 及采集条件。默认 pooled threshold 每次运行重新拟合，因此必须从预先确定的盲法校准集计算阈值、冻结后再应用于所有项目图像。依赖 matplotlib，目前不作为主程序额外依赖。不得把旧脚本未验证输出视作准确性认证。

未提交任何原始实验图片或测量数据。

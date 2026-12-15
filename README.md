# BioImage Adaptive Lab
科研图像自适应定量工作站 · Stage 5 / v0.7.3-dev

CPU-first, offline-first, Windows desktop target. This project is independent of BioImage-Quant-Pro.

## 用户手册与稳定性维护
- [中文版图文使用手册（PDF）](docs/BioImage-Adaptive-Lab_User_Manual_CN.pdf)
- [维护排错记录](docs/maintenance-audit.md)

当前暂停新增功能，优先实际运行排错、用户文档与稳定性测试。PDF基于对应源码的实际Qt截图及合成教学图，非实验数据。

## 开始使用（开发版）
Python 3.11:
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py
```
命令行：`python engine.py nc output image.tif`（可指定多张图片；算法 ID: nc, migration, invasion, ihc）。

## 已有候选算法
- Transwell migration/invasion: 2048×1536, 8-bit RGB crystal violet; color segmentation and LoG candidate count.
- Nuclear/cytoplasmic fluorescence: 850×850, 8-bit RGB composite TIFF, R target/G phalloidin/B DAPI; perinuclear cytoplasm approximation.
- IHC H-score: H-DAB color deconvolution and perinuclear DAB; calibrated for historical 40× lung images. Not a generic IHC gold standard.

All are candidates; reproducibility is not accuracy validation. No original experimental image or unpublished result is committed. Keep acquisition and algorithm version identical within each experiment. Outputs include masks/overlays, measurements and run fingerprint. No network calls. Never execute untrusted AI-generated scripts outside a real sandbox.

## Roadmap
1. Core runner, source/parameter provenance, seed algorithms (initial implementation).
2. Desktop preview, channel inspection, zoom, manual correction, usability tests.
3. Manual ChatGPT review bundle import/export and version registry.
4. Validation against blinded annotations; freeze/rollback and project lock.
5. Optional officially supported AI integration; no browser scraping.
6. Windows packaging and clean-system acceptance. No EXE yet.

Research use only; not clinically validated.

## 本地算法库与冻结版本
详见 [算法库与项目锁定](docs/algorithm-library.md)。外部 ZIP 仅进入隔离区，不会自动执行。命令行及桌面入口已接入；实际 Windows 验收待完成。

## 图像工作台（Stage 2 初版）
双图同步缩放及拖动、荧光通道显示、原始轮廓与Mask叠加（透明度可调）、单图预分析和批量分析已实现，待双平台验收。通道/Mask设置仅改变显示；保存的计算结果不受影响。单图预览与批量结果分别保存，不将单视野当成独立生物学重复。原始轮廓保持原合并图颜色。当前仍限制RGB8，不自动降位深。手动修正和对象级联动后续开发。

## Transwell 人工精修
详见 [人工精修规范](docs/manual-correction.md)。仅支持迁移/侵袭，修正结果另存，不覆盖自动结果。新核质比候选算法 1.0.1 增加逐细胞实例标签保存与独立重算函数；已接入人工ROI编辑（新增/排除细胞、核/胞质补擦、撤销及重算）；待双平台验收。旧冻结版本不受影响。

## ChatGPT 网页复核
详见 [复核数据包](docs/chatgpt-review.md)。本地手动导出单视野ZIP，可选指定人工修正版；无自动上传。返回的新版算法尚未接通可信执行审批。

## 视野级结果版本管理
可明确选择每个视野自动结果或一份人工修正版，再另存汇总CSV，保留来源、自动值、修正版ID、审计及父结果哈希；不自动采用最新版本，不合并生物学重复。

## 参数自适应与候选对照
新增AI算法改进工作台，导出JSON模板、导入受控参数提案、同一批校准图片新旧算法独立运行、并排识别图和差异报告。外部Python仍隔离；旧冻结项目保持原版本。详见 [参数提案](docs/parameter-proposals.md)。

## Stage 4：受控算法策略扩展
核质比1.1.0增加绿色信号引导的核种子分水岭候选策略（默认仍为原核周方法），支持通过数值提案切换，尚需真实图像验证。

人工参考集评分：详见 [验证规范](docs/reference-validation.md)，提供独立标注模板、封存哈希与新旧算法评分CLI。

## 冻结算法匹配
导入图片、选择实验类型并确认通道/采集条件后，点击匹配冻结算法。检查全部图片RGB8与尺寸、可信冻结状态、完整性及运行环境。默认版本排在前面，不等于最佳准确率。用户确认后锁定项目，原图列表保留。没有兼容版时不自动执行其他算法。

## 外部专项算法源码审核
支持全新实验类型的独立源码ZIP规范及本地隔离审核工作台，详见 [扩展包规范](docs/external-algorithm-package.md)。不执行外部源码，不自动安装依赖，审核不授予执行许可。

实验性外部算法Docker试运行：[隔离协议](docs/external-trial.md)。普通算法不依赖Docker，外部算法须完整试运行、人工审核后独立冻结，复用时仍走容器。

[Stage 4历史真实图像回归记录](docs/stage4-regression.md)。外部算法项目锁定及复用桌面入口已接入，需实际Docker Desktop验收。
## Stage 5 专项候选包
[IHC核阳性率、IHC DAB面积、BODIPY脂滴](docs/specialist-starters.md)：提供源码及ZIP生成器，固定校准阈值，仍需真实图像验证。

新增通用荧光MFI、Filipin及组织双标区域关联候选包。仅测RGB8图像，固定背景及阳性阈值；双标像素重叠不是细胞双阳性率。
新增mCherry-GFP-LC3、MitoTracker网络和单细胞IBA1形态候选包（二维、像素单位；未验证真实图像准确性）。

统一主工作台已接入10种安装自带专项候选的CPU运行、中文校准、预览、批量及AI复核包；无需Docker。外部导入Python仍走隔离容器。本地专项永久冻结与项目锁定待接入。
本地专项冻结及物理尺度校准：见 [规范](docs/local-specialist-freeze.md)。固定算法、参数、环境及尺度；可重启复用，安装版本不符时拒绝替换。
[专项Mask精修](docs/specialist-corrections.md)：五种专项支持独立人工修正、重新测量、逐视野结果选择及AI复核。
BODIPY与IHC核阳性率新增实例标签、对象增删、拆分合并与分类精修；使用新版运行结果。
LC3红绿斑点及组织双标独立通道精修已接入主工作台（候选）。
14种算法均有人工审核入口，其中组织逐细胞双标及H-score仅支持固定ROI分类审核，非完整几何编辑。
七种二值Mask编辑器新增连续拖刷、多边形选区及撤销快捷键；实例编辑暂保留单击。
Stage 5.8新增[本地专项独立参考验证](docs/specialist-validation.md)，先以CLI开放，真实独立标注仍待提供。
主工作台新增专项独立验证窗口（标注目录、封存、评分与报告；标注使用独立工具）。
Stage 6.1：五类实验导航、紧凑文件操作、可折叠高级工具与左侧滚动区；保留全部算法ID及冻结逻辑。
Stage 6.2：高级工具按需加载，原图显示复用、Mask LUT、流式哈希及表格批量更新。
IHC核识别独立研发候选与公开开发集对照；默认计算及冻结版本不变。
新增主工作台自定义分析需求入口：指标ID及单位覆盖查询、可选样例协作包、人工上传ChatGPT及外部算法审核复用。
自定义冻结算法可从主工作台打开锁定项目、预览、批量运行、导出及复核；仍需相同本地Docker镜像。
外部算法V2：独立二值/实例标签层、分层预览、完整性校验和独立容器镜像。
V2汇总型自定义算法新增可信声明式重算及独立人工修正版。
自定义结果逐视野版本选择及单实例层逐对象重算规则2。
Stage 6.5：可选文本AI服务配置（OpenAI、DeepSeek、兼容接口）；密钥不落普通配置文件，显式发送、用户控制token与会话次数，返回文本不执行。
可选API视觉协作：明确选择并预览RGB8快照、单独同意图像发送、主图与有记录哈希的自动轮廓复核。
Codex官方CLI协作入口：状态检查、复制需求和手动回传候选；不提取登录令牌，不自动执行代理。
Windows可选系统凭据保存/读取/删除，服务URL绑定，不保存明文密钥。
运行环境助手：查询本地Docker服务、V1/V2候选镜像及历史冻结镜像ID；手动构建指导，内置算法无需Docker。
外部冻结镜像按ID备份与本机恢复；校验源码与冻结记录，不自动执行。
外部冻结算法与新候选同图隔离对照，独立报告、双版本预览及完整性核验。
Stage 7.1：主工作台高级工具分组、双行图像工具栏、可拖动结果区及实际Qt离屏布局检查。
Stage 7.2：IHC固定公开开发集扩展及未评分保留集；CPU局部背景校正与多尺度LoG实验候选，默认算法不变。
Stage 7.3–7.4：IHC保守种子/弱鞍点合并研发候选，同图开发比较与真实图重复批量资源观察。
原始8/16-bit荧光独立通道工作台（MFI/面积/区域关联及单通道脂滴候选）与历史实测候选登记：[使用说明](docs/native-fluorescence.md)。旧RGB8执行身份不变；原始入口精修/冻结待接入。
## BioSlide Studio handoff (experimental)
Open `handoff.json` from the matching BioSlide target using the new import entry, or start with `--bioslide-handoff <path>`. Local hash and image structure verification; explicit mapping and parameter review. No automatic analysis, result return, or accuracy claim. No changes to frozen algorithm implementations. New CI pending.

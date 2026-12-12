# 算法库与项目锁定（Stage 1.3–1.5 开发版）

- 本地 SQLite 保存内容寻址算法包，SHA256 由规范化清单和全部源码哈希确定。
- capture 从当前安装的内置源码生成可信候选包。import 只登记待审核外部包，不执行、不冻结。
- freeze 需要本地非空审核记录及人工意见；仅冻结版本，不宣称准确性达标。
- activate 选择新项目默认版本，也可切回旧冻结版本；已有项目的锁不受影响。
- lock 为一个实验目录建立不可覆盖的版本锁。换版本必须另建重分析目录并整批重新运行。
- run 校验哈希和 Python/依赖/平台后，将已冻结的可信源码快照在独立进程中执行。
- 不会联网。独立进程不是安全沙箱，禁止执行外部 AI 代码。本地数据库不是抵御本机管理员篡改的安全边界。
- 当前算法包规范仅支持四个内置入口，暂不提供任意新算法执行权限。导入未知格式会拒绝。
- 输出包括原有 CSV、Mask、Overlay、运行环境及项目锁定记录。历史环境不一致时拒绝运行，不自动替换算法。
- 审核记录原件需用户保留；库记录其 SHA256、文件名和意见，不复制原始实验图像。
- 实验级算法版本锁不能替代生物学重复、人工标注与盲法验证。

## 示例（Windows开发环境）
```powershell
python registry.py capture nc
python registry.py list
# 用返回的64位ID替换 PACKAGE_ID，并提供真正的审核记录
python registry.py freeze PACKAGE_ID qc-review.txt --note "记录人工复核的范围和局限"
python registry.py activate PACKAGE_ID
python registry.py lock "D:\BioImage\Experiment01" nc
python registry.py run "D:\BioImage\Experiment01" "D:\Images\field1.tif"
python registry.py export PACKAGE_ID nc-package.zip
python registry.py import nc-package.zip
```

桌面界面顶部提供算法中心、打开 / 锁定实验项目和返回候选预览三个入口。先登记内置算法，人工审核并冻结，设为新项目默认，再选择独立实验目录。外部 ZIP 只登记在隔离区。当前桌面代码尚待实际运行验收。

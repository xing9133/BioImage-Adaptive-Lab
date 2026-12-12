# 外部专项算法源码包 v1（仅隔离审核）
用于接收ChatGPT针对全新实验类型设计的Python源码，不限于四种内置实验。ZIP仅含manifest.json、algorithm.py、README.md；不得包含其他文件、绝对路径或依赖安装脚本。源码SHA256必须与清单一致。
清单示例：
```json
{"schema":1,"algorithm_id":"bodipy_droplets","name":"BODIPY脂滴","version":"0.1.0","input":"rgb8_array_v1","metrics":{"droplet_count":"count","positive_area":"px2"},"dependencies":["numpy","scipy","scikit-image"],"scope":"说明图像类型、通道、尺度、验证限制","source_sha256":"填写algorithm.py真实SHA256"}
```
约定入口 analyze(image, params)，image为RGB8 NumPy数组，params为JSON参数字典；建议返回summary、objects、mask、overlay与可选实例标签，后续需正式运行协议验收。目前不执行也不检验返回值。算法中心→外部专项源码审核，导入后可查看源码、清单、AST风险提示并导出人工审核报告。包以内容哈希存入本地external-quarantine，不进入可信可执行算法库。无风险提示不是安全证明，人工审核也不授予执行权限。禁止自动安装外部依赖、任意Python执行或把普通子进程当沙箱。后续需要真正的OS/VM隔离、资源限制、无网络及受控数据交换测试才能开放执行。

新增实验性隔离试运行入口，见 [Docker试运行](external-trial.md)。原规范中的审核本身仍不授予执行或冻结权限；仅经用户主动确认、无静态风险提示、可用本地Docker环境才允许独立试运行。返回协议已限定为summary/objects/mask字典，不接收外部overlay或实例标签。

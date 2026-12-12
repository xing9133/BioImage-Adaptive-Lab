# Stage 6.5 AI服务第一阶段
高级工具→AI服务配置。官方OpenAI固定https://api.openai.com/v1及max_completion_tokens；DeepSeek固定https://api.deepseek.com及max_tokens；兼容中转填HTTPS base URL和适配的输出参数，模型ID用户按服务可用列表填写。仅Chat Completions非流式文本，不调用工具，不自动读取文件、不上传图、不执行代码、不自动重试。OpenAI store=false并非零保留承诺。明确确认请求及服务端计费；连接测试也可能计费。Python标准库HTTPS，拒绝重定向，禁用环境代理，不关闭TLS验证；需企业代理的环境可能无法连接。API响应文本及用量来自服务；未报告用量显示未知，不猜测价格。用户配置单次输出token、会话请求次数、超时；会话次数重启归零，不是费用硬上限，服务端限额仍需自行设置。超时为网络阻塞超时而非绝对总时限。非密钥配置持久化；密钥使用用户配置的环境变量或本窗口临时输入，不保存到普通文件，不读取ChatGPT/Codex登录令牌。不能将Plus订阅当API额度。独立代码不修改算法或冻结身份。测试使用模拟HTTP响应，真实API密钥未提供，不宣称已完成真实调用。
自定义需求→AI文本协作：未确认指标时只请求整理定义，不提供打包按钮；确认指标后请求纯JSON候选，用户审阅文本后可生成三文件ZIP，程序计算源码哈希并静态检查指标及源码，不自动登记、安装、试运行或冻结。截断响应不允许打包；静态风险提示需审核。图片仍通过既有手动ZIP流程。模型调用是否成功及候选质量需真实API及图像验证。
## 显式图像协作
高级工具→当前图像AI复核；或自定义需求→AI图像协作。仅用户主动选择1–3张RGB8图像，单图≤4194304像素，合计无损PNG≤12MiB。不自动缩小或改位深；去除元数据及文件名，不保证匿名化。主工作台仅在原图/自动overlay的记录哈希符合时附加轮廓，否则不发送未验证轮廓。请求前显示快照预览、尺寸及哈希，独立确认文本、图像、服务商及计费。OpenAI/兼容视觉模型通过image_url data URL；DeepSeek官方文本适配器拒绝图像。连接测试不发送图像。返回仅定性建议或待审候选；不能代替实际量化。无真实密钥测试，使用模拟传输验证精确PNG字节及无路径泄露。参考 https://developers.openai.com/api/docs/guides/images-vision?api-mode=chat 。
## Codex官方授权协作（第一阶段）
高级工具或自定义需求→Codex协作。官方CLI自行运行codex login，官方保存并复用登录状态；本工具不读取auth.json、keyring或浏览器令牌。显式检查可信本地原生CLI，固定argv login status、无shell、15秒超时、丢弃stdout/stderr；Windows .cmd包装器请手动在终端操作。仅退出码0表示CLI报告已登录，不保证订阅、模型、额度。复制文本需求并手动交给Codex，确认指标后可粘贴完整JSON生成候选ZIP，仍须隔离审核。没有自动codex exec、代理访问本机科研文件或自动登录，后续评估官方沙盒与配置隔离后再实现。测试为模拟状态返回，不是真实账号验收。官方文档 https://learn.chatgpt.com/docs/auth 与 https://learn.chatgpt.com/docs/cli/reference 。
## Windows凭据管理
可选显式保存、读取及删除API Key，使用Win32 CredWriteW/CredReadW/CredDeleteW，CRED_TYPE_GENERIC与CRED_PERSIST_LOCAL_MACHINE（当前用户、本机跨登录会话）。绑定服务类型、完整基础URL及密钥别名；更换URL或别名清空输入，不跨服务自动复用。用户重启后保存的非密钥配置加载，再点读取已保存密钥即可，无需重新输入。非Windows仍用环境变量或临时输入，无明文回退。当前用户权限下的其他程序可能访问凭据；不适合共享账号；删除本地凭据不撤销远端密钥。真实Windows测试使用随机独立目标和非秘密fixture，完成后删除；无登录会话时明确跳过。参考 https://learn.microsoft.com/windows/win32/api/wincred/ns-wincred-credentialw 。
## 运行环境助手
高级工具→运行环境。只读诊断CLI、本地context、Linux容器服务、V1/V2候选镜像以及每个冻结记录的准确镜像ID。状态present仅说明当前存在且未声明卷，不证明安全或算法准确性。拒绝远程Docker端点。提供固定构建命令，用户在可信源码目录手动执行；不安装、不拉取、不自动更新或删除镜像。旧镜像缺失不能依赖重建tag恢复。参见 https://docs.docker.com/desktop/setup/install/windows-install/ 与 https://docs.docker.com/desktop/settings-and-maintenance/backup-and-restore/ 。
## 已冻结自定义算法改进
主工作台当前图像AI复核→改进冻结算法（文本或原图＋轮廓）。仅允许完整成功、父项目与所有原图/结果完整性一致的外部冻结运行。准备可审阅文本：原源码、固定参数、指标契约、当前自动指标、实际问题；无原文件名或本地路径的自动填入（源码/用户文本本身仍需人工检查）。图像仍显式同意。候选ZIP要求相同algorithm_id、不同version、不同源哈希及相同指标ID/单位；生物学含义、分母及准确性需人工审核，不能由哈希证明。无自动执行或晋升。保留原冻结项目；可用历史版本独立重分析。
## 历史外部运行环境备份
运行环境→备份冻结镜像：按完整ID导出单镜像无标签Docker save tar，并保存已核验源码ZIP与冻结JSON及各文件SHA256。恢复仅针对仍在本地算法库存在的相同冻结记录，检查档案、配置摘要、清单及无命名引用；用户确认可信自建备份后本地load，随后检查镜像ID，不启动镜像、不拉取、不删除或主动更新标签。单档8GiB限制；不支持任意OCI归档或全部注册库迁移，历史本地Python环境仍需另行保留。哈希非签名，不能把第三方备份当可信来源。
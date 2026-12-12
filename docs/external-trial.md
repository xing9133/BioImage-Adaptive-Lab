# 外部Python隔离试运行（实验性）
仅使用本地Linux Docker容器，Docker Desktop需要用户自行安装、启用Linux容器；普通内置算法完全不依赖Docker。首次由用户在仓库根目录执行 docker build -t bioimage-external-runner:1 sandbox（安装依赖需联网）。镜像及Docker daemon必须来自可信环境。运行时按实际镜像ID执行，拒绝远程context、无镜像时不拉取、不挂载主机文件、不共享Docker socket、禁用网络、非root、只读根目录、CPU/内存/pids限制、超时与输出限制。容器隔离并不等于绝对安全，Docker daemon本身仍为高信任组件；高敏感数据建议独立VM。当前尚未实际验收Windows Docker Desktop。
外部源码包仍在隔离库，审核有风险提示时拒绝试运行；无提示不代表安全。用户主动选择图片并填写审核意见。输入为RGB8数组、JSON有限数值参数；analyze(image,params)返回字典，必须只有summary（与manifest.metrics一致的有限数字或null）、objects（数值字段列表）、mask（同尺寸uint8 0/255 NumPy数组）。宿主只解码JSON与原始二值字节，不加载pickle、外部代码或图片编码器产物。宿主根据原图及Mask生成轮廓。科学正确性须另行验证。输出独立保存，当前不允许外部试运行版本冻结或自动进入正式库。无Docker、异常或超限时拒绝，不回退宿主执行。
桌面入口：算法中心 → 外部专项源码审核 → 隔离试运行。填写审核意见、JSON参数，选择非敏感校准图片及输出目录，后台线程执行；失败不会回退到宿主。当前试运行报告可查看，尚未连接正式冻结和主工作台算法匹配。

## 外部冻结及项目复用
完成全部校准图试运行后，核验trial.json、汇总、各视野Mask/Overlay/对象哈希、唯一输入及镜像ID，提供人工审核意见后才允许冻结。冻结记录独立于内置注册库，绑定源码包、参数与镜像ID；项目使用external-lock.json锁定。复用仍走容器，无宿主执行回退。镜像不匹配拒绝运行。当前冻结属于技术复现锁定，非生物准确性认证；仅支持单二值Mask协议。旧镜像应自行保留；更换镜像需重做验证。外部冻结记录和试运行原件需用户备份。
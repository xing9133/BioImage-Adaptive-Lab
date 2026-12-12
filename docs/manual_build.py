"""Build the illustrated Chinese user manual, fixed A4 pages, no private images."""
import argparse,os,sys
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader

W,H=A4
NAVY="#18354A";TEAL="#167C83";INK="#24384A";MUTED="#566D80";PALE="#EAF3F4";LINE="#D8E3EA"
def color(s):return colors.HexColor(s)
FONT=os.environ.get("MANUAL_FONT","/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
pdfmetrics.registerFont(TTFont("ManualCN",FONT,subfontIndex=0))
P=ParagraphStyle("text",fontName="ManualCN",fontSize=10.8,leading=16.4,textColor=color(INK),wordWrap="CJK",spaceAfter=0)
SM=ParagraphStyle("small",parent=P,fontSize=9.1,leading=13.4,textColor=color(MUTED))
TITLE=ParagraphStyle("title",parent=P,fontSize=23,leading=29,textColor=color(NAVY))
SUB=ParagraphStyle("sub",parent=P,fontSize=13,leading=18,textColor=color(TEAL))
CODE=ParagraphStyle("code",parent=P,fontSize=9.7,leading=14.3,textColor=color(NAVY))
class Manual:
    def __init__(self,path,shots,sha):
        self.c=canvas.Canvas(str(path),pagesize=A4,pageCompression=1)
        self.c.setTitle("BioImage Adaptive Lab 中文图文使用手册")
        self.c.setAuthor("BioImage Adaptive Lab");self.shots=Path(shots);self.sha=sha[:12];self.n=0
        self.y=0
    def para(self,s,style=P,indent=0):
        p=Paragraph(escape(s).replace("\n","<br/>"),style)
        w=W-88-indent;_,h=p.wrap(w,900)
        self.y-=h
        if self.y<50:raise RuntimeError(f"Page {self.n} overflow: {s[:60]}")
        p.drawOn(self.c,44+indent,self.y);self.y-=7
    def page(self,title,kicker):
        if self.n:self.c.showPage()
        self.n+=1;c=self.c;c.setFillColor(color(NAVY));c.rect(0,H-10,W,10,fill=1,stroke=0)
        c.setFont("ManualCN",9);c.setFillColor(color(MUTED));c.drawString(44,H-36,"BIOIMAGE ADAPTIVE LAB  /  用户手册")
        c.drawRightString(W-44,H-36,kicker)
        c.setStrokeColor(color(LINE));c.line(44,39,W-44,39)
        c.setFont("ManualCN",8);c.drawString(44,24,"研发版 v0.7.2-dev  |  2026-12-12  |  "+self.sha)
        c.drawRightString(W-44,24,f"{self.n:02d}")
        self.y=H-61;self.para(title,TITLE);self.y-=5
    def head(self,s):self.para(s,SUB)
    def steps(self,items):
        for i,s in enumerate(items,1):self.para(f"{i:02d}  {s}")
    def note(self,s):
        p=Paragraph(escape(s),SM);_,h=p.wrap(W-112,900);y=self.y-h-18
        if y<50:raise RuntimeError(f"Page {self.n} note overflow")
        self.c.setFillColor(color(PALE));self.c.roundRect(44,y,W-88,h+18,7,fill=1,stroke=0)
        self.c.setFillColor(color(TEAL));self.c.rect(44,y,3,h+18,fill=1,stroke=0)
        p.drawOn(self.c,56,y+9);self.y=y-10
    def image(self,name,caption,max_h=300):
        im=ImageReader(str(self.shots/(name+".png")));iw,ih=im.getSize()
        scale=min((W-88)/iw,max_h/ih);w,h=iw*scale,ih*scale
        self.y-=h
        if self.y<55:raise RuntimeError(f"Image overflow page {self.n}")
        self.c.setStrokeColor(color(LINE));self.c.rect((W-w)/2-1,self.y-1,w+2,h+2,fill=0,stroke=1)
        self.c.drawImage(im,(W-w)/2,self.y,w,h,mask="auto");self.y-=8;self.para(caption,SM)
    def flow(self,labels):
        n=len(labels);gap=13;bw=(W-88-(n-1)*gap)/n;h=44;y=self.y-h
        for i,label in enumerate(labels):
            x=44+i*(bw+gap);self.c.setFillColor(color(PALE));self.c.roundRect(x,y,bw,h,5,fill=1,stroke=0)
            st=ParagraphStyle("flow",parent=SM,alignment=1,textColor=color(NAVY))
            p=Paragraph(escape(label),st);_,ph=p.wrap(bw-8,h)
            p.drawOn(self.c,x+4,y+(h-ph)/2)
            if i<n-1:
                self.c.setStrokeColor(color(TEAL));self.c.line(x+bw+2,y+h/2,x+bw+gap-2,y+h/2)
                self.c.line(x+bw+gap-5,y+h/2+3,x+bw+gap-2,y+h/2);self.c.line(x+bw+gap-5,y+h/2-3,x+bw+gap-2,y+h/2)
        self.y=y-14
    def finish(self):self.c.save()

def build(path,shots,sha):
    m=Manual(path,shots,sha)
    page,para,head,steps,note,image,flow=m.page,m.para,m.head,m.steps,m.note,m.image,m.flow
    page("科研图像自适应定量工作站","封面")
    head("BioImage Adaptive Lab  |  中文图文使用手册")
    para("面向临床科研、基础实验与生物医学图像分析人员。无需编写代码即可使用内置候选算法；复杂新指标可通过独立审核的自定义算法扩展。")
    image("workspace_results","图 1  实际 Qt 主工作台渲染；使用程序生成的教学合成图与真实计算结果，不是实验数据。",310)
    flow(["导入原图","校准与预览","批量分析","审核与导出","冻结复用"])
    note("研究用途。所有内置算法仍为候选，不能把软件可运行、重复性或冻结等同于生物学准确性。未打包 EXE；需按本手册安装 Python 环境。")
    para("版本：v0.7.2-dev 维护阶段  /  适用源码提交："+sha,SM)
    para("项目：https://github.com/xing9133/BioImage-Adaptive-Lab",SM)
    page("快速索引：按任务查阅","导航")
    for a,b in [("首次安装与输入规范","03"),("主界面与日常分析（单图、批量、尺度）","04–06"),("14种算法适用范围与主要指标","07–09"),("人工精修与最终结果导出","10–11"),("独立参考验证与版本冻结","12–13"),("本地没有算法怎么办：自定义需求","14"),("外部算法审核、隔离、V2及复用","15"),("AI配置与图像复核、Codex","16–17"),("新旧算法对照与历史环境","18–19"),("故障排查、科研质量控制与备份","20–21")]:
        para(a+"     ……     "+b)
    head("普通用户从哪里开始？")
    flow(["安装","第04页导入","第07–09页选算法","第10–11页审核导出"])
    note("第一次使用只需要主工作台。高级工具、AI、Docker、冻结库不是所有实验的必需步骤。先验证图像和分割，再决定是否进入高级功能。")
    page("安装及输入图像规范","入门 01")
    head("Windows 开发版安装")
    steps(["在可信的 GitHub 项目主页下载源码或 git clone。解压/进入项目目录；保留 requirements.txt 与完整源码结构。安装 Python 3.11 x64。","打开 PowerShell（无需激活环境），在源码根目录依次运行以下命令。","首次启动可离线使用内置算法，安装依赖时需要网络；若出现 Qt DLL 报错，优先重建完整环境，不在旧环境卸载共享 Qt 组件。"])
    para("py -3.11 -m venv .venv\n.venv\\Scripts\\python.exe -m pip install -r requirements.txt\n.venv\\Scripts\\python.exe app.py",CODE)
    head("原图要求")
    para("支持读取 PNG/JPEG/TIFF/WebP/BMP 的兼容 RGB 8-bit 图像；部分 RGB(A) 8-bit TIFF 可读。当前不是原生 16-bit、Z-stack、独立多通道文件或全切片 WSI 工作站。应保留原始采集文件，不能为方便定量随意拉伸、压缩或降位深。")
    para("历史 Transwell 候选为 2048×1536 结晶紫；核质比候选为 850×850 RGB(A) TIFF（R目的蛋白、G鬼笔环肽、B DAPI）。其他专项也需确认像素大小与采集方式。")
    note("默认使用 requirements.txt 完整依赖；研究型 StarDist/TensorFlow 及轻量 Qt 候选不是当前普通用户安装要求。内置14种算法不需要 Docker、GPU 或 API。")
    page("主工作台：四个区域","入门 02")
    image("workspace_empty","图 2  实际启动界面（空项目）。默认隐藏高级工具。",316)
    steps(["01 导入原始图片：点击“＋ 添加图片”，可多选文件；继续添加会追加，重复路径跳过。清空仅清除界面列表及当前结果。","02 选择专项算法：先选实验类别，再选具体算法。查看适用条件，必要时校准参数与物理尺度。","03 原图 / 分割结果：左右同步缩放，切换通道、轮廓、Mask叠加、纯Mask；拖动分隔条调整区域大小。","04 视野定量结果：查看每张图状态，进行人工精修、结果导出、AI复核或独立验证。"])
    note("新增图像后重新分析；旧磁盘结果保留。同名图片可悬停查看完整路径。")
    page("从单图预览到批量计算","入门 03")
    image("workspace_results","图 3  合成示例的实际批量工作台。绿色图形及数值仅用于操作教学。",300)
    steps(["导入同一种实验、同一采集条件的一批原图；选中一张代表性校准图。","选择算法并核对通道。需要校准时点击“校准参数”。先做“单图预分析”，选择独立的候选结果目录。","切换“识别轮廓”与“纯 Mask”，检查漏检、误检、邻近对象粘连、边缘和背景。调整后重新预分析；显示通道与透明度不改变计算。","确定同批固定参数后点击“批量分析”，查看状态与输出目录。点击不同视野核对识别，不使用单图预分析替代全批。"])
    note("内置算法部分失败仍保留各视野状态；失败不记作0，不能整批冻结或验证。解决原因后重跑，不按预期组间趋势调参。")
    page("参数校准与物理尺度","入门 04")
    image("parameters","图 4  实际通用荧光 MFI 参数窗口。其他专项根据指标显示不同字段。",270)
    head("如何校准")
    steps(["选择目标通道（R=0、G=1、B=2），按染色实验确认，不根据屏幕颜色猜测。","空白字段是必须校准的数值。用盲法校准图评估背景、阳性阈值、最小面积等；默认值只是候选。","在同一批次保持阈值、通道、曝光和尺度一致。修改参数后旧界面结果失效，重新分析。"])
    head("物理尺度")
    para("“物理尺度”输入显微镜标定的 µm/px，记录依据。仅等方像素；长度乘尺度，面积乘尺度平方，保留原像素指标。不同像素大小分开校准；不能仅凭放大倍数推算。")
    note("历史四个内置算法走原固定参数/受控提案路线；10种专项才提供通用参数与尺度对话框。")
    page("算法速查 1：细胞功能与荧光","算法 01")
    head("Transwell 迁移 / 侵袭")
    para("输入：2048×1536、结晶紫 RGB8。输出：候选细胞数与染色阳性面积等。两者共用分割计数框架；膜孔、Matrigel残留、染色碎屑需人工复核。计数点与面积Mask独立修正。")
    head("蛋白核质比（NC）")
    para("输入：850×850 RGB(A) TIFF，R目的蛋白、G鬼笔环肽、B DAPI。输出：候选核/胞质红光强度、逐细胞核质比与视野汇总。核周胞质代理不等于真实完整细胞边界；零分母记缺失；默认不扣背景。")
    head("通用荧光 MFI")
    para("指定目标通道、固定背景和阳性阈值。输出全视野MFI、背景校正MFI、阳性面积/比例、阳性区MFI、积分及饱和比例。全视野和阳性区域是不同分母；背景校正保留有符号值。")
    head("组织双标 · 区域关联")
    para("A/B须为不同通道；校准各阈值、背景及最小面积。输出A/B面积、交集面积、交集/A、交集/B、区域内另一通道强度。适合IBA1/CD68或IBA1/Aβ区域关联探索，不等于细胞双阳性率、内吞或分子相互作用。")
    flow(["目标通道A","目标通道B","独立区域","像素交集","方向性比例"])
    page("算法速查 2：组织细胞与免疫组化","算法 02")
    head("组织双标 · 逐细胞候选")
    para("三个独立RGB通道：DAPI核、细胞标记A、目标B。核种子有界核周ROI。输出有效/排除核、A阳性候选、A/B双阳性候选、双阳性/A阳性、A候选内B平均强度。A用面积比例，B用核或核周平均强度；不是完整细胞分割。")
    head("IHC H-score")
    para("输入 H-DAB RGB8。按历史40倍肺组织参数识别核周DAB并分为0/1/2/3级，H-score = 各级阳性百分比×级别之和（0–300）；分类可人工审核，不重画核几何。核周矩形近似可能混入邻近细胞。")
    head("IHC 核阳性率")
    para("固定DAB阈值及核候选面积、距离、偏心率。输出总核数、阳性核数、阳性百分比、平均核DAB代理。Mask为阳性核；实例标签保留全部核。公开开发测试显示核识别仍有明显偏差，必须复核，未验证阳性分类。")
    head("IHC 阳性面积 / IOD / AOD")
    para("校准组织代理阈值与DAB阈值。输出组织代理面积、阳性面积、阳性/组织与阳性/视野、DAB IOD及AOD代理。基于颜色分解的光密度代理，不等于仪器标定的绝对光密度。")
    note("IHC不同抗体、核/胞浆定位、染色深浅及倍率可能要求不同算法。不能把核阳性率、阳性面积率和H-score混用。")
    page("算法速查 3：脂质、细胞器与形态","算法 03")
    head("BODIPY 脂滴")
    para("指定目标通道、固定阈值、面积上下限、平滑和可选分水岭拆分。输出脂滴数、面积及视野面积比例、平均面积、阳性强度、积分和饱和比例。默认按整个视野，不是每细胞脂滴数量。")
    head("Filipin 胆固醇")
    para("通常蓝通道，仍需核对染料。固定背景与阳性阈值；输出全视野及阳性区强度、面积等。若DAPI同通道无法分离；信号代理不是绝对游离胆固醇浓度。")
    head("mCherry-GFP-LC3")
    para("红/绿独立通道，固定阈值、斑点大小与重叠比例。输出红斑数、红绿重叠分类、红单阳性分类、未匹配绿斑QC及红斑面积。低重叠不等于已证明自噬溶酶体；不直接证明自噬通量。")
    head("MitoTracker 网络")
    para("单通道二维前景与骨架：连通区域数、面积、强度、骨架长度、端点、交汇簇等。连通区域并非真实单线粒体计数，不能由此推断膜电位。")
    head("IBA1 单细胞形态")
    para("输入完整、孤立单细胞裁图；多连通区域或接触边缘拒绝分析。输出面积、周长、凸包、实心度、圆度、长短轴、骨架长度及分支代理。骨架包含胞体；不提供真实突起树/Sholl或活化状态诊断。")
    note("以上10种专项均需要结合独立参考验证。RGB8和二维限制适用于当前工作台；高位深或3D实验先保留原数据。")
    page("人工精修：修改识别而非原图","审核 01")
    image("correction","图 5  实际专项Mask精修窗口，教学合成图。",285)
    steps(["先运行成功，选中对应视野，点击“人工精修”。浏览模式平移缩放；切换补充/擦除、选定半径（原图像素）。","二值编辑器支持拖刷及多边形；逐点闭合后Ctrl+Enter完成，Esc取消选区，Ctrl+Z撤销；二值/NC最多50步，受缓存限制。","实例/双通道编辑器按ID操作：选择、增删、补擦；部分支持相邻合并、两点拆分、分类覆盖/恢复。不同算法支持不同操作。","重新定量，填写实际审核理由，保存独立修正版。原始图、自动结果和冻结算法不覆盖。"])
    note("Transwell计数点与面积不联动。核质比须保留核/胞质配对；H-score及逐细胞双标仅固定ROI分类审核。IHC组织分母固定。旧运行无标签需重跑，不能推断缺失实例。")
    page("选择最终版本与结果导出","审核 02")
    image("results","图 6  实际批量结果版本选择；默认自动结果，存在人工修正版时可逐视野选择。",270)
    steps(["点击“结果导出”。检查视野名、状态；每张图明确选择自动或某一份人工修正版。","选择“导出独立汇总 CSV”，另存新文件。输出包含定量值、来源及追溯记录；不同重算规则不能混用。","保留整个运行目录，不仅是CSV。常见文件：summary.csv、provenance.json或trial.json、每视野Mask/轮廓/objects.csv、实例标签、独立audit.json。不同算法输出略有差别。","CSV可导入Excel/Prism等；核对单位、分母和缺失值，按动物/患者/独立培养批次聚合，避免把多个视野作为独立生物学重复。"])
    note("图像结果目录和原图都需要保留；文件哈希不匹配时拒绝验证/导出。不能手工改CSV使其匹配期望结果。")
    page("独立参考验证：不要用预测当真值","审核 03")
    image("validation","图 7  实际本地专项独立验证窗口。",282)
    steps(["先完成完整成功批量运行（非单图预分析），点击“独立验证”。选择校准集或保留验证集，填写标注者、协议和预设点容差。","准备标注目录；独立标注者仅查看原图，不查看自动或人工修正预测。按照清单提供同尺寸0/255 PNG与原图像素坐标x,y CSV。","完成独立性声明，封存参考文件哈希，然后评分。查看每层/每视野Dice、IoU、Precision、Recall及适用的中心匹配F1和计数误差。","用不同患者、动物或样本的留出图验证；不在保留集反复调参。重复图像哈希检查不等于患者级独立。"])
    note("冻结只是技术版本固定，不是准确性认证。传统算法新旧对照的Dice是算法间一致性；独立参考Dice才与标注比较。")
    page("算法冻结与实验项目锁定","高级 01")
    image("library","图 8  实际算法中心；空库是正常初始状态。",238)
    head("三种版本管理方式")
    para("历史4种：高级工具→算法中心→登记内置算法→人工确认并冻结→设为新项目默认（或匹配冻结算法）；保存真实审核证据，受控候选需完整对照报告。")
    para("本地10种专项：校准参数/尺度→完整批量→独立审核→主工作台“审核冻结”→“匹配冻结算法”→独立实验目录。算法中心可查看本地专项冻结记录。")
    para("外部自定义：通过源码审核、隔离试运行及审核冻结，再点击“使用已冻结自定义算法”并选实验目录。")
    flow(["完成校准","审核验证","冻结","锁定项目","重启复用"])
    note("项目锁绑定版本、参数、环境及尺度。换版本新建独立目录；不手改锁。打开旧项目后重新导入原图。历史环境不兼容时保留旧软件，不自动替换。")
    page("没有合适算法：填写自定义需求","高级 02")
    image("custom_request","图 9  实际自定义分析需求窗口，填写的是教学示例，不代表已有逐细胞脂滴算法。",315)
    steps(["主工作台“＋ 自定义分析需求”，输入实验、通道、采集条件及中文指标。说明统计对象、分母和所需单位。","默认中文模式先整理定义；高级精确模式每行输入英文ID | 单位 | 定义与分母，再点击“检查本地指标覆盖”。匹配不等于适用。","找不到合适算法时，可导出ChatGPT开发协作ZIP（默认不含图片；可明确选择最多3张代表图），或使用AI文本/图像协作。","核对协作包中的CHATGPT_REQUEST.txt；自行上传ChatGPT网页并确认指标定义，再获取候选算法ZIP。"])
    note("不要上传未经授权的未发表数据。去除文件名和元数据不等于完全匿名；图像像素本身也可能敏感。")
    page("外部算法：审核、试运行及复用","高级 03")
    image("external","图 10  实际外部源码隔离审核窗口。未导入候选时没有可运行算法。",268)
    steps(["进入算法中心→外部专项源码审核（自定义需求也可进入）。导入含manifest.json、algorithm.py、README.md的候选ZIP。阅读源码及适用条件；静态审核无警告不等于安全。","确认本地Linux Docker镜像；可导入独立parameters.json（源码哈希绑定）生成数值表单。选真实盲法校准图、固定参数和审核意见，隔离试运行并查看结果。","独立验证后“审核后冻结”；主界面使用已冻结自定义算法锁定新项目。V2可分层预览，最多四个额外二值/实例层。","V2人工精修需源/冻结身份绑定的可信重算规则，先复现原自动汇总与对象表；不支持任意跨层归属。"])
    note("外部算法必须隔离执行。禁止将AI返回的任意Python直接在主机运行；普通内置算法不需要Docker。")
    page("AI服务配置与视觉复核","高级 04")
    image("ai","图 11  实际AI服务配置窗口（Linux渲染）；无真实密钥，无网络请求。Windows另有系统凭据按钮。",305)
    steps(["高级工具→AI服务配置。选择OpenAI官方、DeepSeek官方或兼容中转。按服务商可用模型填ID，确认HTTPS基础地址及输出token字段。","输入临时API Key或配置对应环境变量；Windows可显式保存、读取和删除系统凭据。保存非密钥设置，避免在共享账户留密钥。","设置单次输出token、会话请求次数、超时。连接测试可能计费，不生成候选；ChatGPT订阅不是API额度。","当前图像AI复核：选择文本或支持视觉的接口，修改请求后重新确认授权；返回文本只供审核，不自动执行。"])
    note("不发送真实密钥给AI，不自动上传文件、不自动重试。调用计数不是费用硬上限；真实付费接口尚需用户验收。")
    page("ChatGPT 网页与 Codex 协作","高级 05")
    image("codex","图 12  实际Codex手动协作窗口，未运行代理或登录命令。",272)
    head("网页复核（不需要API）")
    para("成功视野→导出AI复核包→选择自动或适用的人工修正版→填写问题→确认本地ZIP。人工检查隐私后自行上传ChatGPT；复核包可能含原始图像元数据、源码、Mask及指标。外部算法复核目前以自动版为主。")
    head("Codex")
    para("高级工具→Codex协作。使用官方CLI自行登录，检查CLI登录状态；复制需求，独立空工作目录手动协作；核查权限与返回内容。已确认指标的场景可粘贴完整候选JSON并生成待审核ZIP。")
    para("软件不读取或刷新登录令牌，不模拟网页登录、不自动启动Codex代理。候选仍走外部算法审核；API与网页协作均不证明算法准确。")
    note("若模型返回截断文本、Markdown包裹或指标不匹配，不能直接打包；先确认完整候选JSON及指标契约。")
    page("改进算法与新旧版本对照","高级 06")
    image("workspace_advanced","图 13  实际展开的高级工具分组：算法与版本、AI与环境。",270)
    head("受控参数改进（历史内置）")
    para("高级工具→AI算法改进：导出参数提案模板，请AI仅填写受控changes与reason；核质比及Transwell候选支持允许范围内的数值修改。导入提案，选同批盲法校准图进行旧/新对照，保留comparison.json与运行目录。")
    head("冻结自定义算法改进")
    para("当前图像AI复核→改进冻结算法（文本或原图+轮廓）。新候选必须同算法ID、不同版本和源码，保持指标名及单位；人工审核生物学含义。导入后打开“新旧候选对照”，两版用各自固定参数运行同一批原图。")
    note("不要以较大效应或较小P值选择算法。新旧差值和Mask一致性不是金标准准确率；独立参考验证后才考虑冻结。")
    page("Docker 与历史运行环境","高级 07")
    image("runtime","图 14  实际运行环境诊断窗口，未安装、拉取或运行容器。",272)
    steps(["仅自定义外部算法需要本地Docker Desktop（Linux容器模式）。高级工具→运行环境→检查本机环境。","在可信源码根目录按所需版本手动执行命令；镜像构建可能联网和占用磁盘。"])
    para("docker build -t bioimage-external-runner:1 sandbox\ndocker build -t bioimage-external-runner:2 sandbox_v2",CODE)
    para("备份冻结镜像按完整ID保存image.tar、candidate.zip、freeze.json、backup.json。恢复仅限自己创建的可信备份，且本地仍有相同冻结记录；不自动执行镜像。")
    para("锁定自定义项目→历史版本 / 独立重分析：同算法其他冻结版本，新建空目录保留旧结果。镜像ID缺失不得用新标签替换。")
    note("本地Python旧版本仍需保留原环境；镜像备份不是全库迁移。缺失镜像实际重新加载、跨机器恢复仍需进一步验收。")
    page("常见错误与故障排查","维护 01")
    for a,b in [
        ("启动失败 / Qt DLL load failed","使用Python 3.11 x64新建虚拟环境并安装完整requirements.txt；避免在已安装的Qt环境中手动卸载共享DLL。"),
        ("图像不能用于RGB8分析","检查文件是否损坏、灰度/16-bit/Z-stack/不支持编码；保留原图，不能盲目转8位。历史算法还需满足指定尺寸与通道。"),
        ("没有识别结果 / 计数偏差很大","核对目标通道、背景、阈值、尺寸、曝光、组织分母；先盲法预分析，不改变实验预期。检查Mask与原图。"),
        ("校准参数 / 冻结按钮不可用","项目已锁定时禁止改参数；冻结需完整成功批量而非单图。退出项目或新建独立校准目录。"),
        ("项目锁缺失、冲突或版本不兼容","锁缺失、冲突或打开后变化均拒绝运行；核对原目录与冻结记录，恢复对应环境，不手改锁。换版本独立重分析。"),
        ("无法显示或导出结果","核对原图与运行文件未被移动、替换或编辑。选新输出文件名；失败记录不作为0。"),
        ("Docker/API错误","内置算法无需Docker。外部先检查本地Linux服务及镜像；API核对地址、模型、权限、额度和TLS，失败不自动重试。")]:
        head(a);para(b)
    page("科研质量、文件管理及版本说明","维护 02")
    head("每批分析的核对清单")
    para("□ 原始采集文件已备份；无损输入、通道、像素大小和采集条件已记录。\n□ 指标定义、分母、排除规则和参数已预先固定；校准与验证独立。\n□ 完整核查误检与漏检，人工修正有统一规则和审核原因。\n□ 每个视野的最终版本明确，原图、自动结果、修正及审核文件保留。\n□ 统计按独立实验单位聚合；软件不替代实验设计与统计学判断。")
    head("建议目录（用户自行管理）")
    para("Experiment_001/\n  originals/  原始采集数据\n  calibration/  校准图及报告\n  reference/  独立标注与评分\n  project/  锁定项目及运行目录\n  exports/  最终CSV及审核记录",CODE)
    head("已知限制与维护")
    para("当前14种内置算法为候选；IHC真实核识别仍有偏差，预训练研究模型不在默认工作台。真实AI接口与Codex授权、物理Windows电脑、大批量大图压力及恢复仍需实际验收。软件不临床验证，不保证无Bug。")
    para("反馈Bug时提供软件提交、操作路径、错误文字、图像格式、算法参数、项目是否锁定及可分享的最小复现；不要公开未发表图或密钥。")
    para("问题反馈：https://github.com/xing9133/BioImage-Adaptive-Lab/issues",SM)
    note("本手册截图均来自维护版真实Qt控件与合成教学数据。开发版界面可能变化，以对应源码为准。")
    if m.n!=21:raise RuntimeError(f"Unexpected manual page count: {m.n}")
    m.finish()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("output",type=Path);p.add_argument("screenshots",type=Path);p.add_argument("sha");a=p.parse_args();build(a.output,a.screenshots,a.sha)

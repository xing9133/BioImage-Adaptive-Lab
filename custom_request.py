"""Non-executable request handoff for unmet image-analysis requirements."""
import io,json,re,uuid,zipfile,hashlib
from pathlib import Path
from PIL import Image
from registry import canonical
from workspace_preview import rgb8,sha
from specialist_packages import SPECS
from workspace_metadata import CATALOG
from specialist_freeze import list_local
from external_freeze import list_frozen

MAX_SAMPLES=3
MAX_PIXELS=4194304
MAX_SOURCE_BYTES=32*1024*1024

def parse_metrics(text):
    result={}
    for line in text.splitlines():
        if not line.strip():continue
        parts=[p.strip() for p in line.split("|",2)]
        if len(parts)!=3:raise ValueError("每行填写：英文指标ID | 单位 | 指标定义及统计分母")
        key,unit,definition=parts
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,63}",key) or key in result or not 0<len(unit)<=80 or not 0<len(definition)<=1000:
            raise ValueError("指标ID、单位或定义无效，或ID重复")
        result[key]=dict(unit=unit,definition=definition)
    if not 1<=len(result)<=32:raise ValueError("需要1–32个指标")
    return result

def validate_need(experiment,channels,conditions,metrics,metric_intent=None):
    vals=(experiment,channels,conditions)
    if any(not isinstance(x,str) or not x.strip() or len(x)>4000 for x in vals):
        raise ValueError("请填写实验目的、通道含义及采集/统计条件")
    if metric_intent is not None:
        if not isinstance(metric_intent,str) or not metric_intent.strip() or len(metric_intent)>4000:raise ValueError("请描述需要检测的指标及统计分母")
        return dict(experiment=experiment.strip(),channels=channels.strip(),conditions=conditions.strip(),metrics={},metric_intent=metric_intent.strip(),metric_contract_confirmed=False)
    return dict(experiment=experiment.strip(),channels=channels.strip(),conditions=conditions.strip(),metrics=parse_metrics(metrics),metric_contract_confirmed=True)

def metric_coverage(need,declared):
    wanted={k:v["unit"] for k,v in need["metrics"].items()}
    if not wanted:return dict(matched=[],missing=[],complete=False)
    exact=[k for k,v in wanted.items() if declared.get(k)==v]
    return dict(matched=exact,missing=[k for k in wanted if k not in exact],complete=len(exact)==len(wanted))

def candidates(registry,need):
    """Exact metric-ID + unit lookup, never infer protocol equivalence from words."""
    if not need["metrics"]:return []
    out=[]
    def add(kind,name,version,scope,metrics,source,identity=None):
        coverage=metric_coverage(need,metrics)
        if coverage["matched"]:out.append(dict(kind=kind,name=name,version=version,scope=scope,source=source,identity=identity,**coverage))
    for kind,s in SPECS.items():
        add(kind,s["name"],s["version"],s["scope"],s["metrics"],"installed_candidate")
    for r in list_local(registry):
        kind=r["identity"]["algorithm"]
        if r["compatible"] and kind in SPECS:
            s=SPECS[kind]
            add(kind,s["name"],r["identity"]["version"],s["scope"],s["metrics"],"local_frozen",r["freeze_id"])
    for r in list_frozen(registry):
        m=r["manifest"]
        add(m["algorithm_id"],m["name"],m["version"],m["scope"],m["metrics"],"external_frozen_requires_docker",r["freeze_id"])
    return sorted(out,key=lambda r:(not r["complete"],-len(r["matched"]),r["source"],r["name"]))

PROMPT="""你正在协助 BioImage-Adaptive-Lab 创建新的科研图像分析候选算法。
先读取 request.json，核对指标定义、统计分母、通道与采集条件；如有关键条件缺失或现有接口无法表达，请明确指出，不猜测、不生成虚假定量结果。
如果metric_contract_confirmed为false，请先根据metric_intent给出拟议指标ID、单位、统计分母、定义及必要通道，等待用户明确确认，不要在未确认时生成算法ZIP。用户确认后，以确认的指标字典作为协议。
如果有 samples/，它们是用户明确选择的RGB8无损像素样例（非完整验证集）。不得将预期组间差异、文件名或样本分组用于调节识别参数。
请先给出可核查的分割、测量、参数校准、盲法参考标注及独立验证方案。再生成一个可下载的候选ZIP（只含 manifest.json、algorithm.py、README.md）。
manifest.json 必须恰好包含：
schema:1; algorithm_id:小写ASCII标识符（字母开头，2–64字符，允许数字和下划线）; name; version; input:"rgb8_array_v1"; metrics:英文指标ID到单位的字典（若request.json已确认指标，则完全相同；否则与用户随后确认的指标字典完全相同）; dependencies:实际使用的库名称列表; scope:明确适用条件与限制; source_sha256: algorithm.py实际字节的SHA256。
algorithm.py 必须有唯一顶层 analyze(image, params)，image为H×W×3 uint8 RGB数组，不读取文件；params为有限数字字典（最多64项），校准参数必须明确；只使用numpy/scipy/skimage/cv2/math。返回dict(summary=...,objects=...,mask=...)；summary必须恰好包含所声明的全部指标，值为有限数字或None，空分母用None；objects为最多10000条数值字段记录，每条最多32字段；mask为同尺寸uint8二值0/255。V1不能返回额外字段，必须说明单一mask的含义。若需要多通道区域、独立对象或核/胞质实例，使用V2：manifest schema=2（其余字段保持，新增layers字典），声明1–4个层（小写字母开头，最多32字符，允许数字下划线），每层恰含type: binary或instances和description。analyze额外返回layers字典，键与声明完全一致，二值层uint8 0/255，实例层int32非负、0背景、最大ID100000、最多10000个非零ID；全部与原图同尺寸，额外层原始字节合计不超过24MiB。说明实例ID与对象表及跨层关系，保留主mask。V2只用独立bioimage-external-runner:2镜像。不支持16位、Z-stack或任意多维数组；无法诚实表达时说明限制。最大4194304像素，不降位深、不猜通道，不使用GPU或新增依赖，不写文件、不联网、不执行外部命令，不用eval/exec/open等。
另可生成独立 parameters.json（不要放入三文件候选ZIP）：schema=1，source_sha256为同一algorithm.py字节哈希，fields为参数ID到对象的字典；每项必须恰有label、unit、description、type（integer或number）、min、max、default（未校准填null），均为明确的数值范围或说明。不得包含表达式或代码。用户可在外部算法审核窗口导入参数表以生成友好校准界面。
README.md记录明确的参数名称、默认值或必须校准项、各指标定义、单位、分母、空结果、分割策略、人工核查与失败条件。包总大小不超过1MiB，源码不超过100000字符。不要声称已运行真实图片或准确性已验证，除非实际完成独立验证并提供证据。
输出候选ZIP后，在本地软件的外部专项算法入口进行隔离审核和Docker试运行。冻结只锁定技术版本，不是准确性认证。
"""

def export_request(need,paths,destination):
    # A request contains no code, full source paths, names, or local registry contents.
    paths=[Path(p) for p in paths]
    if len(paths)>MAX_SAMPLES:raise ValueError("最多选择3张代表图")
    files={};samples=[];seen=set()
    for i,p in enumerate(paths,1):
        if p.stat().st_size>MAX_SOURCE_BYTES:raise ValueError("样例原文件超过32MiB")
        before=sha(p);a=rgb8(p)
        if sha(p)!=before:raise ValueError("原图读取期间变化")
        if not 0<a.shape[0]*a.shape[1]<=MAX_PIXELS:raise ValueError("样例超过外部算法像素限制")
        if before in seen:raise ValueError("样例重复")
        seen.add(before)
        # Lossless RGB pixel copy, removing filename and metadata. This is NOT de-identification.
        name=f"samples/field-{i:02d}.png";buf=io.BytesIO()
        Image.fromarray(a).save(buf,format="PNG")
        files[name]=buf.getvalue()
        samples.append(dict(file=name,shape=list(a.shape),dtype="uint8",source_sha256=before,
                            png_sha256=hashlib.sha256(files[name]).hexdigest()))
    request=dict(schema=1,request_id=uuid.uuid4().hex,**need,samples=samples,
                 sample_role="development_examples_only",execution_backend="external_rgb8_v1_or_v2_docker",
                 no_automatic_upload=True,accuracy_certified=False)
    files["request.json"]=canonical(request)
    files["CHATGPT_REQUEST.txt"]=PROMPT.encode("utf-8")
    files["files-sha256.json"]=canonical({k:hashlib.sha256(v).hexdigest() for k,v in files.items()})
    with Path(destination).open("xb") as f:
        with zipfile.ZipFile(f,"w",zipfile.ZIP_DEFLATED) as z:
            for name,blob in files.items():z.writestr(name,blob)
    return Path(destination)

"""Convert explicit text responses to review-only candidate packages; no execution."""
import io,json,zipfile
from pathlib import Path
from registry import canonical,digest
from extension_review import inspect_external,MAX_BYTES
from external_protocol import parse_json

def text_prompt(need,prompt):
    if not need.get("metric_contract_confirmed"):
        return "以下仅有文本需求，没有提供任何图像。请先整理指标ID、单位、统计分母、适用条件及必要通道，指出缺失信息。不要生成候选源码或声称看过原图。\n"+json.dumps(need,ensure_ascii=False,indent=2)
    return ("以下只有文本，没有图像；不得声称已检查原图或验证准确性。根据确认指标设计候选算法。"
            "如条件不足请直接说明。若可设计，返回一个纯JSON对象（不要Markdown代码围栏），仅含manifest、source、readme三个键。"
            "manifest为原候选清单对象但省略source_sha256；source为algorithm.py字符串；readme为README.md字符串。"
            "本地程序计算源码SHA256并生成待审核ZIP，禁止自行执行。指标名和单位必须完全符合确认清单。"
            "以下为原接口说明；其中ZIP交付要求替换为上述JSON输出格式。\n"+prompt+"\n确认需求：\n"+json.dumps(need,ensure_ascii=False,indent=2))

def build_candidate(text,expected_metrics,parent_manifest=None):
    if not isinstance(expected_metrics,dict) or not expected_metrics:raise ValueError("必须先确认指标字典")
    if not isinstance(text,str) or len(text.encode("utf-8"))>MAX_BYTES:raise ValueError("候选文本过大")
    data=parse_json(text)
    if not isinstance(data,dict) or set(data)!={"manifest","source","readme"}:raise ValueError("仅接受约定JSON对象，不解析Markdown或任意命令")
    m=data["manifest"];source=data["source"];readme=data["readme"]
    if not isinstance(m,dict) or "source_sha256" in m or m.get("metrics")!=expected_metrics:raise ValueError("候选清单与已确认指标不一致")
    if not isinstance(source,str) or not isinstance(readme,str) or not readme.strip():raise ValueError("缺少源码或说明")
    raw=source.encode("utf-8")
    m=dict(m,source_sha256=digest(raw))
    if parent_manifest is not None:
        if m.get("algorithm_id")!=parent_manifest["algorithm_id"] or m.get("version")==parent_manifest["version"] or m["source_sha256"]==parent_manifest["source_sha256"]:
            raise ValueError("改进候选必须保持算法ID、使用新版本及不同源码")
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json",canonical(m));z.writestr("algorithm.py",raw);z.writestr("README.md",readme.encode("utf-8"))
    blob=buf.getvalue()
    report,_=inspect_external(blob)
    return blob,report

def save_candidate(text,expected_metrics,destination,parent_manifest=None):
    blob,report=build_candidate(text,expected_metrics,parent_manifest)
    with Path(destination).open("xb") as f:f.write(blob)
    return report

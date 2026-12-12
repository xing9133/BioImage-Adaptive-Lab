"""Prepare a verified parent candidate for explicit AI-assisted improvement."""
import json,zipfile
from pathlib import Path
from registry import digest
from external_workspace import checked_run
from extension_review import get_external
from ai_vision import prepare
from ai_candidate import text_prompt
from custom_request import PROMPT
from ai_service import MAX_PROMPT_BYTES

def improvement_request(registry,project,run,sources,folder,question,vision=False):
    if not isinstance(question,str) or not question.strip() or len(question)>4000:raise ValueError("请说明实际误检、漏检或算法问题")
    record,meta,rows=checked_run(registry,project,run,sources)
    row=next((r for r in rows if r["folder"]==folder),None)
    if row is None:raise ValueError("选定视野不属于完整运行")
    m=record["manifest"];pid=record["package_id"]
    report,_=get_external(registry,pid)
    with zipfile.ZipFile(registry.root/"external-quarantine"/(pid+".zip")) as z:raw=z.read("algorithm.py")
    if digest(raw)!=m["source_sha256"] or report["manifest"]!=m:raise ValueError("父源码身份不符")
    need=dict(metric_contract_confirmed=True,metrics={k:{"unit":v,"definition":"Preserve the parent source and documentation metric definition"} for k,v in m["metrics"].items()})
    # Avoid transmitting original filenames, absolute paths, raw registry records or sample groups.
    context=dict(parent_manifest=m,parent_parameters=record["params"],parent_freeze_id=record["freeze_id"],
                 observed_automatic_metrics={k:row["metric_"+k] for k in m["metrics"]},
                 parent_source=raw.decode("utf-8-sig"),requested_issue=question.strip())
    prompt=text_prompt(need,PROMPT)
    if vision:prompt=prompt.replace("以下只有文本，没有图像；不得声称已检查原图或验证准确性。","附有该视野原图及自动轮廓，只能定性复核；不得声称已验证准确性。")
    prompt+="\n改进要求：同一algorithm_id、不同version、不同实际源码；保持全部指标名称、单位、分母及生物学定义，若需改变定义则停止并说明需新算法。不得依据目标组间趋势调参。返回候选JSON，不修改父算法。以下是已验证来源的父候选与当前自动指标（不是独立真值）：\n"+json.dumps(context,ensure_ascii=False,indent=2)
    if len(prompt.encode("utf-8"))>MAX_PROMPT_BYTES:raise ValueError("父源码与需求超过文本请求上限；请使用手动复核包")
    images=prepare([sources[folder],Path(run)/folder/"overlay.png"],["Original RGB","Automatic overlay"],[row["input_sha256"],row["overlay_sha256"]]) if vision else ()
    return prompt,images,m

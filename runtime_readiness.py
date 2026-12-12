"""Read-only local Docker readiness; no install, pull, build, migration or execution."""
import json,re,shutil,subprocess
from external_runner import cli,IMAGE
from external_freeze import list_frozen

def inspect_environment(registry):
    out={"cli_available":bool(shutil.which("docker")),"local_linux":False,"context":None,"error":None,"runners":[],"frozen":[]}
    if not out["cli_available"]:
        out["error"]="未安装Docker CLI；内置算法仍可正常使用";return out
    try:
        context=cli(["context","show"]).decode().strip()
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+",context):raise ValueError("无效Docker context")
        detail=json.loads(cli(["context","inspect",context]))[0]
        host=detail["Endpoints"]["docker"]["Host"]
        if not host.startswith(("unix://","npipe://")):raise ValueError("当前Docker端点非本地；拒绝访问")
        out["context"]=context;prefix=["--context",context]
        if cli(prefix+["info","--format","{{.OSType}}"]).strip()!=b"linux":raise ValueError("需要Linux容器模式")
        out["local_linux"]=True
    except (ValueError,RuntimeError,OSError,KeyError,IndexError,TypeError,subprocess.SubprocessError) as e:
        out["error"]=str(e) if isinstance(e,ValueError) else "Docker服务或本地上下文不可用；请启动Docker Desktop并检查Linux模式"
        return out
    def inspect(ref,expected=None):
        try:obj=json.loads(cli(prefix+["image","inspect",ref]))[0]
        except subprocess.CalledProcessError:return {"status":"missing_or_unavailable","image_id":None}
        except (ValueError,OSError,KeyError,IndexError,TypeError,subprocess.SubprocessError):return {"status":"unknown","image_id":None}
        ident=obj.get("Id")
        if not isinstance(ident,str) or not re.fullmatch(r"sha256:[0-9a-f]{64}",ident) or (expected and ident!=expected) or obj.get("Config",{}).get("Volumes"):
            return {"status":"rejected","image_id":None}
        return {"status":"present","image_id":ident}
    for version,tag in ((1,IMAGE),(2,"bioimage-external-runner:2")):
        out["runners"].append(dict(version=version,tag=tag,**inspect(tag)))
    cache={}
    for r in list_frozen(registry):
        ident=r["runner_image_id"]
        if not isinstance(ident,str) or not re.fullmatch(r"sha256:[0-9a-f]{64}",ident):
            state={"status":"rejected","image_id":None}
        else:
            if ident not in cache:cache[ident]=inspect(ident,ident)
            state=cache[ident]
        out["frozen"].append(dict(freeze_id=r["freeze_id"],name=r["manifest"]["name"],version=r["manifest"]["version"],
                                  required_image_id=ident,**state))
    return out

BUILD_COMMANDS="docker build -t bioimage-external-runner:1 sandbox\ndocker build -t bioimage-external-runner:2 sandbox_v2"

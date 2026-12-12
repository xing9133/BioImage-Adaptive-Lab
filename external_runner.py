"""Opt-in Docker Linux trial backend. No host execution fallback."""
import os,subprocess,shutil,threading,time,uuid,re,json
from pathlib import Path
import cv2
from PIL import Image
from algorithms.seed import rgb8
from registry import canonical,stamp,digest
from engine import sha,write_csv
from extension_review import get_external
from external_protocol import request,decode_result,decode_v2,MAX_REPLY,MAX_V2_REPLY

IMAGE="bioimage-external-runner:1"
def cli(args,timeout=15):
    exe=shutil.which("docker")
    if not exe:raise RuntimeError("未安装Docker；不允许退回宿主Python执行")
    env={k:v for k,v in os.environ.items() if k not in ("DOCKER_HOST","DOCKER_CONTEXT","DOCKER_TLS_VERIFY","DOCKER_CERT_PATH")}
    return subprocess.run([exe,*args],env=env,capture_output=True,check=True,timeout=timeout).stdout

def backend(version=1,required_image=None):
    if version not in (1,2):raise ValueError("未知运行协议")
    if required_image is not None and not re.fullmatch(r"sha256:[0-9a-f]{64}",required_image):raise ValueError("冻结镜像ID无效")
    context=cli(["context","show"]).decode().strip()
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+",context):raise RuntimeError("无效Docker context")
    detail=json.loads(cli(["context","inspect",context]))[0]
    host=detail["Endpoints"]["docker"]["Host"]
    if not host.startswith(("unix://","npipe://")):raise RuntimeError("拒绝远程Docker端点")
    prefix=["--context",context]
    if cli(prefix+["info","--format","{{.OSType}}"]).strip()!=b"linux":raise RuntimeError("需要Linux容器模式")
    target=required_image or (IMAGE if version==1 else "bioimage-external-runner:2")
    try:obj=json.loads(cli(prefix+["image","inspect",target]))[0]
    except subprocess.CalledProcessError as e:raise RuntimeError("本地冻结镜像缺失，禁止下载或自动替换" if required_image else "本地候选运行镜像缺失") from e
    image=obj["Id"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",image):raise RuntimeError("无效镜像ID")
    if required_image is not None and image!=required_image:raise ValueError("冻结镜像身份不符")
    if obj["Config"].get("Volumes"):raise RuntimeError("镜像声明了卷，拒绝执行")
    return prefix,image

def command(prefix,image,name):
    return prefix+["run","--rm","-i","--name",name,"--pull","never","--network","none",
                   "--read-only","--user","65532:65532","--cap-drop","ALL",
                   "--security-opt","no-new-privileges","--pids-limit","64","--memory","1g",
                   "--memory-swap","1g","--cpus","1","--ipc","none","--log-driver","none",
                   "--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=64m","--no-healthcheck",image]

def execute(prefix,image,payload,timeout=90,reply_limit=MAX_REPLY):
    if reply_limit not in (MAX_REPLY,MAX_V2_REPLY):raise ValueError("非法输出限制")
    name="bioimage-trial-"+uuid.uuid4().hex
    exe=shutil.which("docker")
    if not exe:raise RuntimeError("Docker不可用")
    env={k:v for k,v in os.environ.items() if k not in ("DOCKER_HOST","DOCKER_CONTEXT","DOCKER_TLS_VERIFY","DOCKER_CERT_PATH")}
    p=subprocess.Popen([exe,*command(prefix,image,name)],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    buffers=[bytearray(),bytearray()];overflow=threading.Event()
    def drain(stream,buf,limit):
        try:
            while chunk:=stream.read(65536):
                if len(buf)+len(chunk)>limit:overflow.set();break
                buf.extend(chunk)
        finally:stream.close()
    def send():
        try:p.stdin.write(payload)
        except (BrokenPipeError,OSError):pass
        finally:p.stdin.close()
    threads=[threading.Thread(target=drain,args=(p.stdout,buffers[0],reply_limit),daemon=True),
             threading.Thread(target=drain,args=(p.stderr,buffers[1],65536),daemon=True),
             threading.Thread(target=send,daemon=True)]
    for t in threads:t.start()
    deadline=time.monotonic()+timeout
    try:
        while p.poll() is None or any(t.is_alive() for t in threads):
            if overflow.is_set():raise RuntimeError("容器输出超限")
            if time.monotonic()>deadline:raise TimeoutError("容器试运行超时")
            time.sleep(.05)
        if overflow.is_set():raise RuntimeError("容器输出超限")
        if p.returncode:raise RuntimeError("容器试运行失败："+bytes(buffers[1])[-2000:].decode(errors="replace"))
        return bytes(buffers[0])
    finally:
        if p.poll() is None:p.kill()
        p.wait(timeout=10)
        # Cleanup remains best effort if the daemon itself becomes unavailable.
        try:cli(prefix+["rm","-f",name],timeout=10)
        except subprocess.CalledProcessError:
            try:
                if cli(prefix+["ps","-a","--filter","name=^/"+name+"$","--format","{{.Names}}"]).strip():
                    raise RuntimeError("容器未能清理："+name)
            except subprocess.SubprocessError as e:raise RuntimeError("无法确认容器清理："+name) from e
        for t in threads:t.join(timeout=1)

def run_external(registry,pid,paths,dest,params,note,progress=lambda *args:None,required_image=None,freeze_id=None):
    if not note.strip():raise ValueError("需要人工源码审核意见")
    report,source=get_external(registry,pid)
    # Static warnings cannot be treated as a safety proof. Reject flagged code for this first backend.
    if report["flags"]:raise ValueError("源码存在静态风险提示；本版不允许运行")
    version=report["manifest"]["schema"]
    prefix,image=backend(version,required_image) if required_image is not None else backend() if version==1 else backend(2)
    if required_image is not None and image!=required_image:raise ValueError("当前镜像与冻结镜像不同；拒绝自动替换")
    paths=[Path(p) for p in paths]
    if not paths:raise ValueError("未选择图片")
    root=Path(dest)/("external-trial-"+uuid.uuid4().hex);root.mkdir(parents=True,exist_ok=False)
    meta=dict(schema=1,package_id=pid,runner_image_id=image,params=params,review_note=note,created=stamp(),
              status="INCOMPLETE",accuracy_certified=False,security_certified=False,manifest=report["manifest"],expected_fields=len(paths),freeze_id=freeze_id)
    (root/"trial.json").write_bytes(canonical(meta))
    rows=[]
    for i,path in enumerate(paths,1):
        folder=root/f"{i:03d}";folder.mkdir()
        row={"field":i,"image":path.name,"status":"ERROR"}
        try:
            h=sha(path);a=rgb8(path);payload=request(a,source,params,version)
            layers={}
            if version==1:
                raw=execute(prefix,image,payload)
                s,objects,mask=decode_result(raw,a.shape,report["manifest"]["metrics"])
            else:
                raw=execute(prefix,image,payload,reply_limit=MAX_V2_REPLY)
                s,objects,mask,layers=decode_v2(raw,a.shape,report["manifest"])
            if sha(path)!=h:raise ValueError("原图发生改变")
            overlay=a.copy()
            cv2.drawContours(overlay,cv2.findContours(mask,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0],-1,(0,230,130),2)
            Image.fromarray(mask).save(folder/"mask.png")
            Image.fromarray(overlay).save(folder/"overlay.png")
            write_csv(folder/"objects.csv",objects)
            row.update(input_sha256=h,status="OK",**{"metric_"+k:v for k,v in s.items()})
            row["mask_sha256"]=sha(folder/"mask.png");row["overlay_sha256"]=sha(folder/"overlay.png");row["objects_sha256"]=sha(folder/"objects.csv")
            if version==2:
                import numpy as np
                for name,layer in layers.items():
                    dest=folder/("layer-"+name+".npy");np.save(dest,layer,allow_pickle=False)
                    row["layer_"+name+"_sha256"]=sha(dest)
        except Exception as e:
            row["status"]="ERROR";row["error"]=str(e)[:2000]
            rows.append(row);write_csv(root/"summary.csv",rows);progress(i,len(paths),row)
            # Fail closed: do not continue after a failed external execution.
            break
        rows.append(row);write_csv(root/"summary.csv",rows);progress(i,len(paths),row)
    meta["status"]="COMPLETE" if len(rows)==len(paths) and all(r["status"]=="OK" for r in rows) else "FAILED"
    meta["summary_sha256"]=sha(root/"summary.csv")
    (root/"trial.json").write_bytes(canonical(meta))
    return root,rows

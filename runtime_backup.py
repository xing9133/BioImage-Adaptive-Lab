"""Backup one trusted external runtime. Restore only against an existing local freeze."""
import json,re,shutil,tarfile,tempfile,uuid
from pathlib import Path
from registry import canonical,stamp,digest
from workspace_preview import sha
from external_freeze import get_frozen
from external_runner import backend,cli
from extension_review import MAX_BYTES,inspect_external

MAX_ARCHIVE=8*1024**3

def local_context():
    context=cli(["context","show"]).decode().strip()
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+",context):raise ValueError("无效Docker上下文")
    obj=json.loads(cli(["context","inspect",context]))[0]
    if not obj["Endpoints"]["docker"]["Host"].startswith(("unix://","npipe://")):raise ValueError("拒绝远程Docker端点")
    prefix=["--context",context]
    if cli(prefix+["info","--format","{{.OSType}}"]).strip()!=b"linux":raise ValueError("需要本地Linux容器")
    return prefix

def archive_identity(path,image_id):
    path=Path(path)
    if not 0<path.stat().st_size<=MAX_ARCHIVE:raise ValueError("镜像档案大小无效")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}",image_id):raise ValueError("镜像ID无效")
    with tarfile.open(path,"r:") as tar:
        names={}
        for m in tar:
            n=m.name
            if len(names)>=20000 or n in names or n.startswith("/") or "\\" in n or ".." in n.split("/") or not (m.isfile() or m.isdir()):
                raise ValueError("不支持的镜像档案条目")
            names[n]=m
        def read(name,limit):
            m=names.get(name)
            if m is None or not m.isfile() or m.size>limit:raise ValueError("镜像档案清单无效")
            with tar.extractfile(m) as f:return f.read(limit+1)
        manifest=json.loads(read("manifest.json",1024*1024))
        if not isinstance(manifest,list) or len(manifest)!=1:raise ValueError("仅支持单镜像备份")
        item=manifest[0]
        if item.get("RepoTags"):raise ValueError("备份不得携带可变镜像标签")
        raw=read(item["Config"],4*1024*1024)
        if json.loads(raw).get("config",{}).get("Volumes"):raise ValueError("镜像声明卷")
        if not isinstance(item.get("Layers"),list) or not item["Layers"] or any(n not in names or not names[n].isfile() for n in item["Layers"]):
            raise ValueError("镜像层不完整")
        config_id="sha256:"+digest(raw)
        if "index.json" in names:
            # Modern Docker may identify an OCI index/manifest rather than config.
            # Verify its complete reachable descriptor graph, including layer bytes.
            import hashlib
            descriptors=json.loads(read("index.json",1024*1024)).get("manifests",[])
            if not isinstance(descriptors,list) or len(descriptors)!=1:raise ValueError("仅支持单镜像索引")
            root=descriptors[0]
            if any(k in root.get("annotations",{}) for k in ("org.opencontainers.image.ref.name","io.containerd.image.name")):raise ValueError("备份包含命名引用")
            if image_id not in (config_id,root.get("digest")):raise ValueError("镜像索引身份不符")
            indexes={"application/vnd.oci.image.index.v1+json","application/vnd.docker.distribution.manifest.list.v2+json"}
            manifests={"application/vnd.oci.image.manifest.v1+json","application/vnd.docker.distribution.manifest.v2+json"}
            verified={};active=set();configs=set()
            def blob(desc,depth=0,kind="graph"):
                if depth>8 or len(verified)>2000 or not isinstance(desc,dict):raise ValueError("OCI图超限")
                ident=desc.get("digest");size=desc.get("size");media=desc.get("mediaType")
                if not isinstance(ident,str) or not re.fullmatch(r"sha256:[0-9a-f]{64}",ident) or type(size) is not int or size<0 or not isinstance(media,str):raise ValueError("OCI描述符无效")
                name="blobs/sha256/"+ident[7:];m=names.get(name)
                if m is None or not m.isfile() or m.size!=size:raise ValueError("OCI blob缺失或大小错误")
                if ident in active:raise ValueError("OCI图循环")
                token=(ident,kind)
                if token in verified:return
                if kind=="graph" and media not in indexes|manifests:raise ValueError("不支持的OCI清单类型")
                active.add(ident)
                try:
                    if kind in ("graph","config"):
                        b=read(name,4*1024*1024)
                        if digest(b)!=ident[7:]:raise ValueError("OCI清单或配置摘要不符")
                        obj=json.loads(b)
                        if kind=="config":
                            configs.add(ident)
                            if obj.get("config",{}).get("Volumes"):raise ValueError("镜像声明卷")
                        elif media in indexes:
                            children=obj.get("manifests")
                            if not isinstance(children,list) or not 1<=len(children)<=64:raise ValueError("OCI索引无效")
                            for child in children:blob(child,depth+1)
                        else:
                            blob(obj["config"],depth+1,"config")
                            layers=obj.get("layers")
                            if not isinstance(layers,list) or len(layers)>256:raise ValueError("OCI层清单无效")
                            for layer in layers:blob(layer,depth+1,"layer")
                    else:
                        h=hashlib.sha256()
                        with tar.extractfile(m) as f:
                            for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
                        if h.hexdigest()!=ident[7:]:raise ValueError("OCI层摘要不符")
                    verified[token]=True
                finally:active.remove(ident)
            blob(root)
            if config_id not in configs:raise ValueError("兼容清单与OCI图不一致")
        elif config_id!=image_id:raise ValueError("镜像配置身份不符")
        if "repositories" in names and json.loads(read("repositories",1024*1024)):raise ValueError("备份包含仓库标签")
    return image_id

def backup(registry,fid,destination):
    r=get_frozen(registry,fid);prefix,ident=backend(r["manifest"]["schema"],r["runner_image_id"])
    dest=Path(destination).resolve();dest.mkdir(parents=True,exist_ok=True)
    target=dest/("external-runtime-"+fid[:12]+"-"+uuid.uuid4().hex)
    tmp=Path(tempfile.mkdtemp(prefix=".runtime-",dir=dest))
    try:
        archive=tmp/"image.tar"
        cli(prefix+["image","save","-o",str(archive),ident],timeout=900)
        archive_identity(archive,ident)
        if get_frozen(registry,fid)!=r:raise ValueError("冻结记录发生变化")
        (tmp/"freeze.json").write_bytes(canonical(r))
        package=(registry.root/"external-quarantine"/(r["package_id"]+".zip")).read_bytes()
        if len(package)>MAX_BYTES or inspect_external(package)[0]["id"]!=r["package_id"]:raise ValueError("源码包发生变化")
        (tmp/"candidate.zip").write_bytes(package)
        info=dict(schema=1,freeze_id=fid,image_id=ident,created=stamp(),scope="external_runtime_only",
                  files={p.name:sha(p) for p in tmp.iterdir()},accuracy_certified=False,security_certified=False)
        (tmp/"backup.json").write_bytes(canonical(info));tmp.rename(target)
    except Exception:
        shutil.rmtree(tmp,ignore_errors=True);raise
    return target

def verify_backup(registry,directory):
    root=Path(directory).resolve()
    expected={"backup.json","freeze.json","candidate.zip","image.tar"}
    if {p.name for p in root.iterdir()}!=expected or any(p.is_symlink() or not p.is_file() for p in root.iterdir()):raise ValueError("备份文件清单不完整")
    for name,limit in (("backup.json",65536),("freeze.json",2*1024*1024),("candidate.zip",MAX_BYTES),("image.tar",MAX_ARCHIVE)):
        if (root/name).stat().st_size>limit:raise ValueError("备份文件超限")
    m=json.loads((root/"backup.json").read_bytes())
    if m.get("schema")!=1 or m.get("scope")!="external_runtime_only" or set(m.get("files",{}))!=expected-{"backup.json"}:raise ValueError("备份清单无效")
    r=get_frozen(registry,m["freeze_id"])
    if m["image_id"]!=r["runner_image_id"] or json.loads((root/"freeze.json").read_bytes())!=r:raise ValueError("仅允许恢复本地已验证的原冻结版本")
    for name,h in m["files"].items():
        if sha(root/name)!=h:raise ValueError("备份文件已修改："+name)
    if inspect_external((root/"candidate.zip").read_bytes())[0]["id"]!=r["package_id"]:raise ValueError("候选包不匹配")
    archive_identity(root/"image.tar",r["runner_image_id"])
    return r,m

def restore(registry,directory):
    root=Path(directory).resolve();r,m=verify_backup(registry,root);prefix=local_context();ident=r["runner_image_id"]
    # Only a missing image is eligible; other inspect errors fail closed.
    import subprocess
    try:cli(prefix+["image","inspect",ident])
    except subprocess.CalledProcessError:pass
    else:
        backend(r["manifest"]["schema"],ident)
        return dict(status="already_present",image_id=ident)
    with tempfile.TemporaryDirectory(prefix="bioimage-restore-") as t:
        p=Path(t)/"image.tar";shutil.copyfile(root/"image.tar",p)
        if sha(p)!=m["files"]["image.tar"]:raise ValueError("备份复制期间变化")
        archive_identity(p,ident)
        cli(prefix+["image","load","-i",str(p)],timeout=900)
    _,image=backend(r["manifest"]["schema"],ident)
    return dict(status="restored",image_id=image)

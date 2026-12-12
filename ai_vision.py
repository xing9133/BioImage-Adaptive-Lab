"""Explicit, bounded RGB8 snapshots for optional AI visual review."""
import io,hashlib
from dataclasses import dataclass
from pathlib import Path
from PIL import Image
from workspace_preview import rgb8,sha

MAX_IMAGES=3
MAX_IMAGE_BYTES=12*1024*1024
MAX_PIXELS=4194304

@dataclass(frozen=True)
class ImageSnapshot:
    png: bytes
    width: int
    height: int
    label: str
    sha256: str

def prepare(paths,labels=None,expected_hashes=None):
    paths=[Path(p) for p in paths]
    if not 1<=len(paths)<=MAX_IMAGES:raise ValueError("请选择1–3张图像")
    labels=labels or ["Field "+str(i+1) for i in range(len(paths))]
    if len(labels)!=len(paths) or (expected_hashes is not None and len(expected_hashes)!=len(paths)):raise ValueError("图像清单不一致")
    result=[];total=0
    for i,p in enumerate(paths):
        if p.stat().st_size>32*1024*1024:raise ValueError("单图原文件超过32MiB")
        before=sha(p)
        if expected_hashes is not None and before!=expected_hashes[i]:raise ValueError("图像与分析记录不一致")
        a=rgb8(p)
        if sha(p)!=before:raise ValueError("图像读取期间变化")
        h,w=a.shape[:2]
        if not 0<h*w<=MAX_PIXELS:raise ValueError("图像超过4194304像素")
        buf=io.BytesIO();Image.fromarray(a).save(buf,format="PNG")
        png=buf.getvalue();total+=len(png)
        if total>MAX_IMAGE_BYTES:raise ValueError("无损PNG合计超过12MiB；请减少样例，不自动缩小")
        result.append(ImageSnapshot(png,w,h,labels[i],hashlib.sha256(png).hexdigest()))
    return tuple(result)

def validate_snapshots(images):
    if not isinstance(images,(list,tuple)) or len(images)>MAX_IMAGES:raise ValueError("图像数量无效")
    total=0
    for im in images:
        if not isinstance(im,ImageSnapshot) or not isinstance(im.png,bytes) or not 0<len(im.png)<=MAX_IMAGE_BYTES:raise ValueError("图像快照无效")
        total+=len(im.png)
        if total>MAX_IMAGE_BYTES or hashlib.sha256(im.png).hexdigest()!=im.sha256:raise ValueError("图像快照超限或已变化")
        with Image.open(io.BytesIO(im.png)) as pic:
            if pic.format!="PNG" or pic.mode!="RGB" or pic.size!=(im.width,im.height) or not 0<im.width*im.height<=MAX_PIXELS:raise ValueError("图像格式不一致")
            pic.verify()
    return tuple(images)

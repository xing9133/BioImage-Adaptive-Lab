"""Read-only layer display; label colors do not encode intensity or measured values."""
import io,re,hashlib
from pathlib import Path
import numpy as np

def load_layer(folder,name,spec,row,shape):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,31}",name):raise ValueError("标签层名称无效")
    path=Path(folder)/("layer-"+name+".npy")
    if path.stat().st_size>24*1024*1024+4096:raise ValueError("标签文件超限")
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=row.get("layer_"+name+"_sha256"):raise ValueError("标签层已变更")
    a=np.load(io.BytesIO(raw),allow_pickle=False)
    if not isinstance(a,np.ndarray) or a.shape!=shape:raise ValueError("标签尺寸不符")
    if spec["type"]=="binary":
        if a.dtype!=np.uint8 or not np.isin(a,[0,255]).all():raise ValueError("二值层无效")
    elif spec["type"]=="instances":
        if a.dtype!=np.int32 or np.any(a<0) or int(a.max())>100000 or len(np.unique(a[a>0]))>10000:raise ValueError("实例层无效")
    else:raise ValueError("标签类型无效")
    return a

def render_layer(image,labels,kind,mode):
    if labels.shape!=image.shape[:2]:raise ValueError("图像尺寸不一致")
    fg=labels>0
    if mode=="foreground":return np.repeat((fg.astype(np.uint8)*255)[:,:,None],3,axis=2)
    if kind=="binary":
        palette=np.array([[0,0,0],[40,230,130]],np.uint8);ids=fg.astype(np.uint8)
    else:
        # Stable colors for each integer ID, not quantitative values.
        n=np.arange(int(labels.max())+1,dtype=np.uint32)
        palette=np.stack((70+(n*71)%186,70+(n*113)%186,70+(n*151)%186),axis=1).astype(np.uint8)
        palette[0]=0;ids=labels
    colors=palette[ids]
    if mode=="labels":return colors
    if mode!="outline":raise ValueError("未知显示模式")
    edges=np.zeros(labels.shape,bool)
    edges[1:,:]|=labels[1:,:]!=labels[:-1,:];edges[:-1,:]|=labels[1:,:]!=labels[:-1,:]
    edges[:,1:]|=labels[:,1:]!=labels[:,:-1];edges[:,:-1]|=labels[:,1:]!=labels[:,:-1]
    edges[0,:]=True;edges[-1,:]=True;edges[:,0]=True;edges[:,-1]=True
    selected=edges&fg;out=image.copy();out[selected]=colors[selected]
    return out

"""Strict host-side result contract. Never deserialize executable objects."""
import base64,json,math
import numpy as np
from registry import canonical
from extension_review import unique

MAX_PIXELS=4194304
MAX_REPLY=12*1024*1024
MAX_INPUT=20*1024*1024
MAX_OBJECTS=10000

def parse_json(raw):
    return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda s:(_ for _ in ()).throw(ValueError("非有限JSON数值")))

def number(v):
    return v is None or (type(v) in (int,float) and abs(v)<=1e15 and math.isfinite(v))

MAX_V2_REPLY=40*1024*1024
MAX_LAYER_BYTES=24*1024*1024

def request(image,source,params,version=1):
    if image.dtype!=np.uint8 or image.ndim!=3 or image.shape[2]!=3 or not 0<image.shape[0]*image.shape[1]<=MAX_PIXELS:
        raise ValueError("仅支持最多4194304像素的RGB8图像")
    if not isinstance(params,dict) or len(params)>64 or any(not isinstance(k,str) or len(k)>64 or not number(v) or v is None for k,v in params.items()):
        raise ValueError("参数必须为有限数值字典")
    if type(version) is not int or version not in (1,2):raise ValueError("未知协议")
    raw=canonical(dict(schema=version,shape=list(image.shape),rgb=base64.b64encode(image.tobytes()).decode(),source=source,params=params))
    if len(raw)>MAX_INPUT:raise ValueError("输入超出限制")
    return raw

def decode_result(raw,shape,metrics):
    if len(raw)>MAX_REPLY:raise ValueError("输出超出限制")
    obj=parse_json(raw)
    if not isinstance(obj,dict) or set(obj)!={"schema","summary","objects","mask"} or type(obj["schema"]) is not int or obj["schema"]!=1:
        raise ValueError("结果结构不符合协议")
    s=obj["summary"]
    if not isinstance(s,dict) or set(s)!=set(metrics) or any(not number(v) for v in s.values()):
        raise ValueError("汇总指标不符合声明")
    rows=obj["objects"]
    if not isinstance(rows,list) or len(rows)>MAX_OBJECTS:raise ValueError("对象数据超限")
    for r in rows:
        if not isinstance(r,dict) or len(r)>32 or any(not isinstance(k,str) or not k.isascii() or not k.replace("_","").isalnum() or len(k)>64 or not number(v) for k,v in r.items()):
            raise ValueError("对象数据仅接受有限数值字段")
    if not isinstance(obj["mask"],str):raise ValueError("Mask格式错误")
    b=base64.b64decode(obj["mask"],validate=True)
    if len(b)!=shape[0]*shape[1]:raise ValueError("Mask长度错误")
    m=np.frombuffer(b,np.uint8).reshape(shape[:2]).copy()
    if not np.isin(m,[0,255]).all():raise ValueError("Mask必须为0/255")
    return s,rows,m


def decode_v2(raw,shape,manifest):
    """Strict numeric arrays only; no pickle, compression, paths or executable objects."""
    if len(raw)>MAX_V2_REPLY:raise ValueError("V2输出超限")
    obj=parse_json(raw)
    if not isinstance(obj,dict) or set(obj)!={"schema","summary","objects","mask","layers"} or type(obj["schema"]) is not int or obj["schema"]!=2:
        raise ValueError("V2结构错误")
    layers=obj.pop("layers")
    specs=manifest["layers"]
    if not isinstance(layers,dict) or set(layers)!=set(specs):raise ValueError("标签层与声明不一致")
    obj["schema"]=1
    s,rows,mask=decode_result(canonical(obj),shape,manifest["metrics"])
    count=shape[0]*shape[1]
    size=sum(count*(1 if f["type"]=="binary" else 4) for f in specs.values())
    if size>MAX_LAYER_BYTES:raise ValueError("标签层总字节超限")
    result={}
    for name,f in specs.items():
        val=layers[name]
        if not isinstance(val,str):raise ValueError("标签层编码错误")
        width=1 if f["type"]=="binary" else 4
        if len(val)!=4*((count*width+2)//3):raise ValueError("标签层长度错误")
        b=base64.b64decode(val,validate=True)
        if len(b)!=count*width:raise ValueError("标签层字节数错误")
        a=np.frombuffer(b,np.uint8 if width==1 else "<i4").reshape(shape[:2]).copy()
        if width==1:
            if not np.isin(a,[0,255]).all():raise ValueError("二值层须为0/255")
        elif np.any(a<0) or int(a.max())>100000 or len(np.unique(a[a>0]))>10000:
            raise ValueError("实例ID范围或数量超限")
        result[name]=a
    return s,rows,mask,result

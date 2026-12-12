"""Executed only inside the dedicated Linux container."""
import sys,base64,json
import numpy as np

def main():
    raw=sys.stdin.buffer.read(20*1024*1024+1)
    if len(raw)>20*1024*1024:raise ValueError("input limit")
    q=json.loads(raw)
    a=np.frombuffer(base64.b64decode(q["rgb"],validate=True),dtype=np.uint8).reshape(q["shape"]).copy()
    a.setflags(write=False)
    ns={"__name__":"external_algorithm"}
    # Arbitrary Python is intentionally allowed INSIDE the isolated container only.
    exec(compile(q["source"],"algorithm.py","exec"),ns)
    if q.get("schema")!=2:raise ValueError("V2 input only")
    r=ns["analyze"](a,q["params"])
    if not isinstance(r,dict) or set(r)!={"summary","objects","mask","layers"}:raise ValueError("result contract")
    mask=r["mask"]
    if not isinstance(mask,np.ndarray) or mask.shape!=a.shape[:2] or mask.dtype!=np.uint8 or not np.isin(mask,[0,255]).all():
        raise ValueError("mask contract")
    def convert(v):
        if isinstance(v,np.generic):return v.item()
        raise TypeError("only JSON scalars")
    layers=r["layers"]
    if not isinstance(layers,dict) or not 1<=len(layers)<=4:raise ValueError("layer count")
    total=0;encoded={}
    for key,v in layers.items():
        if not isinstance(v,np.ndarray) or v.shape!=a.shape[:2] or v.dtype not in (np.dtype("uint8"),np.dtype("int32")):raise ValueError("layer contract")
        total+=v.nbytes
        if total>24*1024*1024:raise ValueError("layer bytes")
        encoded[key]=base64.b64encode(v.astype("<i4",copy=False).tobytes() if v.dtype==np.int32 else v.tobytes()).decode()
    sys.stdout.write(json.dumps(dict(schema=2,summary=r["summary"],objects=r["objects"],mask=base64.b64encode(mask.tobytes()).decode(),layers=encoded),allow_nan=False,default=convert,separators=(",",":")))
if __name__=="__main__":main()

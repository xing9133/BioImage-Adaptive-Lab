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
    r=ns["analyze"](a,q["params"])
    if not isinstance(r,dict) or set(r)!={"summary","objects","mask"}:raise ValueError("result contract")
    mask=r["mask"]
    if not isinstance(mask,np.ndarray) or mask.shape!=a.shape[:2] or mask.dtype!=np.uint8 or not np.isin(mask,[0,255]).all():
        raise ValueError("mask contract")
    def convert(v):
        if isinstance(v,np.generic):return v.item()
        raise TypeError("only JSON scalars")
    sys.stdout.write(json.dumps(dict(schema=1,summary=r["summary"],objects=r["objects"],mask=base64.b64encode(mask.tobytes()).decode()),allow_nan=False,default=convert,separators=(",",":")))
if __name__=="__main__":main()

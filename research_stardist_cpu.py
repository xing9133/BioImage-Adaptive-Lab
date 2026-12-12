"""Optional research-only StarDist CPU inference, using a pinned official weight archive.
Not imported by the desktop app or installed by default. H&E to IHC domain shift.
"""
import hashlib,io,zipfile,json,time,os
from pathlib import Path
from urllib.request import urlopen,Request
import numpy as np

URL="https://github.com/stardist/stardist-models/releases/download/v0.1/python_2D_versatile_he.zip"
SHA256="f1696ef0631bd7e1c0e5c0d3017e2b4c6a95e284c6aab9c22fc2f08317817b28"
NAME="2D_versatile_he"
REQUIRED={"config.json","thresholds.json","weights_best.h5"}
LIMIT=64*1024*1024
PARAMETERS=dict(percentile_low=1.,percentile_high=99.8,n_tiles=[1,1,1],threads=2)

def unpack_model(blob,root,expected=SHA256):
    if len(blob)>LIMIT or hashlib.sha256(blob).hexdigest()!=expected:raise ValueError("Official model archive hash mismatch")
    root=Path(root);selected={}
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        entries=z.infolist()
        if len(entries)>64 or sum(i.file_size for i in entries)>LIMIT:raise ValueError("Model archive bounds")
        for item in entries:
            name=Path(item.filename)
            if name.is_absolute() or ".." in name.parts or "\\" in item.filename or item.flag_bits&1:raise ValueError("Invalid archive member")
            if name.name in REQUIRED and not item.is_dir():
                if name.name in selected:raise ValueError("Duplicate model file")
                selected[name.name]=z.read(item)
    if set(selected)!=REQUIRED:raise ValueError("Required model files missing")
    if not selected["weights_best.h5"].startswith(b"\x89HDF\r\n\x1a\n"):raise ValueError("Expected HDF5 weights")
    conf=json.loads(selected["config.json"]);thresholds=json.loads(selected["thresholds.json"])
    if conf.get("n_channel_in")!=3 or conf.get("n_dim")!=2:raise ValueError("Unexpected model input")
    if any(type(thresholds.get(k)) not in (int,float) or not 0<float(thresholds[k])<1 for k in ("prob","nms")):raise ValueError("Invalid model thresholds")
    root.mkdir(parents=True,exist_ok=False)
    for k,b in selected.items():(root/k).write_bytes(b)
    return dict(archive_sha256=expected,files={k:hashlib.sha256(b).hexdigest() for k,b in selected.items()},thresholds=thresholds)

def load_model(root):
    # CPU only; no training, no user input paths or arbitrary pretrained identifiers.
    os.environ["CUDA_VISIBLE_DEVICES"]="-1"
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL","2")
    import tensorflow as tf
    tf.config.set_visible_devices([],"GPU")
    tf.config.threading.set_intra_op_parallelism_threads(PARAMETERS["threads"])
    tf.config.threading.set_inter_op_parallelism_threads(PARAMETERS["threads"])
    if tf.config.get_visible_devices("GPU"):raise RuntimeError("GPU must be disabled")
    from stardist.models import StarDist2D
    with urlopen(Request(URL,headers={"User-Agent":"BioImage-Adaptive-Lab research benchmark"}),timeout=60) as r:
        blob=r.read(LIMIT+1)
    identity=unpack_model(blob,Path(root)/NAME)
    start=time.perf_counter()
    model=StarDist2D(None,name=NAME,basedir=str(root))
    identity["model_load_seconds"]=time.perf_counter()-start
    return model,identity

def predict(model,image,thresholds):
    if image.shape!=(512,512,3) or image.dtype!=np.uint8:raise ValueError("Expected original RGB8 development tile")
    from csbdeep.utils import normalize
    x=normalize(image,PARAMETERS["percentile_low"],PARAMETERS["percentile_high"],axis=(0,1),clip=False)
    z,_=model.predict_instances(x,n_tiles=tuple(PARAMETERS["n_tiles"]),prob_thresh=thresholds["prob"],nms_thresh=thresholds["nms"],show_tile_progress=False)
    z=np.asarray(z)
    if z.shape!=image.shape[:2] or not np.issubdtype(z.dtype,np.integer) or np.any(z<0) or int(z.max())>100000:raise ValueError("Invalid predicted labels")
    return z.astype(np.int32)

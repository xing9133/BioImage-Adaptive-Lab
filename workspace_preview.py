"""Read-only display I/O; avoid importing the scientific execution stack on startup."""
import hashlib
from pathlib import Path
import numpy as np
from PIL import Image

def rgb8(path):
    path=Path(path)
    if path.suffix.lower() in (".tif",".tiff"):
        import tifffile
        a=tifffile.imread(path)
    else:
        with Image.open(path) as im:a=np.asarray(im)
    if a.dtype!=np.uint8 or a.ndim!=3 or a.shape[-1] not in (3,4):
        raise ValueError("仅接受8-bit RGB(A)合并图；不自动降位深、不猜测通道。")
    return np.ascontiguousarray(a[:,:,:3])

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
    return h.hexdigest()

def file_signature(path):
    s=Path(path).stat()
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)

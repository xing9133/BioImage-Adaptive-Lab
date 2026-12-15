import hashlib,json
import numpy as np
import tifffile
import pytest
from bioslide_receive import load_handoff,select_planes

def test_bioslide_receiver(tmp_path):
    uid="a"*32
    p=tmp_path/"C01.tif";tifffile.imwrite(p,np.arange(100,dtype=np.uint16).reshape(10,10))
    data={"format":"bioslide-analysis-handoff","version":1,"engine":"adaptive-lab","input_mode":"native-yx","analysis_performed":False,"display_adjustment_applied":False,"resampling":"none","fields":[{"field_id":uid,"group":"Control","roi":{"uid":uid,"angle":0,"width":10,"height":10},"files":[{"path":"C01.tif","channel":0,"alias":"DAPI","axes":"YX","dtype":"uint16","bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}]}]}
    f=tmp_path/"handoff.json";f.write_text(json.dumps(data),encoding="utf-8")
    parsed=load_handoff(f,"adaptive-lab")
    assert select_planes(parsed,[0])==[[str(p.resolve())]]
    with pytest.raises(ValueError):load_handoff(f,"other")
    p.write_bytes(b"bad")
    with pytest.raises(ValueError):load_handoff(f,"adaptive-lab")

import hashlib,json,tempfile,unittest
from pathlib import Path
import numpy as np
import tifffile
from bioslide_receive import load_handoff,select_planes

class BioSlideReceiveTests(unittest.TestCase):
    def test_receiver(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);uid="a"*32
            p=root/"C01.tif";tifffile.imwrite(p,np.arange(100,dtype=np.uint16).reshape(10,10))
            data={"format":"bioslide-analysis-handoff","version":1,"engine":"adaptive-lab","input_mode":"native-yx","analysis_performed":False,"display_adjustment_applied":False,"resampling":"none","fields":[{"field_id":uid,"group":"Control","roi":{"uid":uid,"angle":0,"width":10,"height":10},"files":[{"path":"C01.tif","channel":0,"alias":"DAPI","axes":"YX","dtype":"uint16","bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}]}]}
            f=root/"handoff.json";f.write_text(json.dumps(data),encoding="utf-8")
            parsed=load_handoff(f,"adaptive-lab")
            self.assertEqual(select_planes(parsed,[0]),[[str(p.resolve())]])
            with self.assertRaises(ValueError):load_handoff(f,"quant-pro")
            p.write_bytes(b"bad")
            with self.assertRaises(ValueError):load_handoff(f,"adaptive-lab")

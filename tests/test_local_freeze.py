import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from registry import Registry
from specialist_local import run_local
from specialist_freeze import freeze_local,get_local,list_local,lock_local,run_locked_local
from physical_scale import validate_scale,scaled_fields

class LocalFreezeTests(unittest.TestCase):
    def test_restart_and_scale(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);db=root/"db";r=Registry(db);p=root/"field.png"
            a=np.zeros((16,16,3),np.uint8);a[2:6,2:6,1]=100;Image.fromarray(a).save(p)
            params=dict(channel=1,threshold=50,background=0)
            scale=dict(um_per_px=.5,evidence="Synthetic scale")
            out,rows=run_local("fluorescence_mfi",[p],root/"trial",params,scale=scale)
            self.assertEqual(rows[0]["positive_area_um2"],4)
            fid=freeze_local(r,out,"Synthetic test only")
            r=Registry(db)
            self.assertEqual(get_local(r,fid)["parameters"],params)
            self.assertTrue(list_local(r,"fluorescence_mfi")[0]["compatible"])
            project=root/"project";lock_local(r,fid,project)
            new,again=run_locked_local(r,project,[p])
            self.assertEqual(again[0]["positive_area_um2"],4)
            self.assertEqual(again[0]["positive_area_px2"],16)
            with patch("specialist_freeze.execution_identity",return_value={}):
                with self.assertRaises(ValueError):run_locked_local(r,project,[p])
            with self.assertRaises(ValueError):r.lock_project(project,"nc")
            self.assertFalse(r.list())
    def test_scale_does_not_change_counts(self):
        s=validate_scale(dict(um_per_px=.25,evidence="calibration"))
        self.assertEqual(scaled_fields({"area_px2":16,"skeleton_length_px":8,"positive_area_percent":50,"count":2},s),
                         {"area_um2":1,"skeleton_length_um":2})
        for v in (0,-1,float("nan"),True):
            with self.assertRaises(ValueError):validate_scale(dict(um_per_px=v,evidence="test"))

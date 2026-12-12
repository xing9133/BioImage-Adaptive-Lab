import unittest,tempfile,zipfile,json
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from specialist_local import run_local,export_local_summary,export_local_review,MODULES
from specialist_packages import SPECS
from engine import sha

class LocalSpecialistTests(unittest.TestCase):
    def test_installed_dispatch_and_review(self):
        self.assertEqual(set(MODULES),set(SPECS))
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"private-group.png"
            a=np.zeros((16,16,3),np.uint8);a[2:6,2:6,1]=100
            Image.fromarray(a).save(p)
            params=dict(channel=1,threshold=50,background=0)
            with patch("external_runner.backend",side_effect=AssertionError("Docker not needed")):
                out,rows=run_local("fluorescence_mfi",[p],root,params)
            self.assertEqual(rows[0]["status"],"OK");self.assertEqual(rows[0]["positive_area_px2"],16)
            self.assertEqual(sha(out/"001/mask.png"),rows[0]["mask_sha256"])
            export_local_summary(out,[p],root/"summary.csv")
            review=export_local_review(p,out,"001",root/"review.zip")
            with zipfile.ZipFile(review) as z:
                self.assertIn("source/algorithm.py",z.namelist())
                self.assertNotIn(b"private-group",z.read("automatic/summary.csv"))
            (out/"001/mask.png").write_bytes(b"bad")
            with self.assertRaises(ValueError):export_local_summary(out,[p],root/"bad.csv")
            with self.assertRaises(ValueError):run_local("../untrusted",[p],root,params)

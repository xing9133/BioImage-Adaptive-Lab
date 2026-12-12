import os,sys,subprocess,tempfile,unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
import numpy as np
from PIL import Image
from viewer import compose_mask
from workspace_preview import rgb8,sha

class WorkspacePerformanceTests(unittest.TestCase):
    def test_metadata_matches_execution_catalog(self):
        from workspace_metadata import CATALOG
        from algorithms.seed import CATALOG as actual
        self.assertEqual(CATALOG,{k:{n:v for n,v in item.items() if n!="params"} for k,item in actual.items()})
        from app import SPECIALIST_CORRECTIONS,CHANNEL_CORRECTIONS,INSTANCE_CORRECTIONS
        from specialist_measure import SUPPORTED
        from specialist_channel_measure import KINDS as CH
        from specialist_instance_measure import KINDS as INS
        self.assertEqual(SPECIALIST_CORRECTIONS,SUPPORTED);self.assertEqual(CHANNEL_CORRECTIONS,CH);self.assertEqual(INSTANCE_CORRECTIONS,INS)
    def test_cold_window_does_not_import_compute_stack(self):
        code="""import sys,tempfile
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
import app
from registry import Registry
with tempfile.TemporaryDirectory() as t:
    q=QApplication([])
    with patch('app.Registry',return_value=Registry(Path(t)/'db')): w=app.Window()
    forbidden={'scipy','skimage','cv2','algorithms.seed','specialist_local','adaptive_dialog','extension_dialog','specialist_validation_dialog'}
    assert not forbidden.intersection(sys.modules), forbidden.intersection(sys.modules)
    w.close()
"""
        r=subprocess.run([sys.executable,"-c",code],capture_output=True,text=True,timeout=60)
        self.assertEqual(r.returncode,0,r.stderr)
    def test_display_decoder_and_digest_parity(self):
        import tifffile
        from algorithms.seed import rgb8 as original
        from engine import sha as old_sha
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);a=np.random.default_rng(3).integers(0,256,(31,42,4),dtype=np.uint8)
            p=root/"a.png";Image.fromarray(a).save(p)
            q=root/"a.tif";tifffile.imwrite(q,a,photometric="rgb")
            for f in (p,q):
                self.assertTrue(np.array_equal(rgb8(f),original(f)));self.assertEqual(sha(f),old_sha(f))
    def test_lut_exact_display_parity(self):
        rng=np.random.default_rng(1);a=rng.integers(0,256,(80,70,3),dtype=np.uint8)
        m=rng.integers(0,2,(80,70,3),dtype=np.uint8)*255
        for kind,mask in (("nc",m),("other",m[:,:,0])):
            regions=[(mask[:,:,0]>0,(0,230,255)),(mask[:,:,1]>0,(255,210,40))] if kind=="nc" else [(mask>0,(40,230,130))]
            for i in range(101):
                alpha=i/100;old=a.copy()
                for selected,color in regions:old[selected]=np.rint(old[selected]*(1-alpha)+np.asarray(color)*alpha).astype(np.uint8)
                self.assertTrue(np.array_equal(old,compose_mask(a,mask,kind,alpha)),(kind,alpha))

import os,tempfile,unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication
from engine import sha
from external_layer_view import load_layer,render_layer
from specialist_preview import SpecialistPreview

class LayerPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_labels_hash_and_gui(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);folder=root/"001";folder.mkdir();a=np.zeros((16,16,3),np.uint8)
            p=root/"source.png";Image.fromarray(a).save(p);Image.fromarray(a).save(folder/"overlay.png")
            z=np.zeros((16,16),np.int32);z[2:6,2:6]=1;z[2:6,6:10]=2
            f=folder/"layer-cells.npy";np.save(f,z,allow_pickle=False)
            row=dict(field=1,status="OK",image="test",input_sha256=sha(p),overlay_sha256=sha(folder/"overlay.png"),layer_cells_sha256=sha(f))
            spec=dict(type="instances",description="nuclear candidates")
            labels=load_layer(folder,"cells",spec,row,(16,16))
            out=render_layer(a,labels,"instances","labels")
            self.assertFalse(np.array_equal(out[3,3],out[3,7]))
            self.assertTrue(np.array_equal(labels,z))
            d=SpecialistPreview(root,[row],[p],layers={"cells":spec});d.layer_combo.setCurrentIndex(1)
            self.assertIn("独立ID数：2",d.info.toPlainText())
            f.write_bytes(b"tampered")
            d.show_field();self.assertIn("标签层已变更",d.info.toPlainText())
            d.close()

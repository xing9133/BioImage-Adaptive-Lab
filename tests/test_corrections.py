import tempfile
import unittest
from pathlib import Path
import numpy as np
from PIL import Image
from engine import sha,write_csv
from corrections import Correction
import json

class CorrectionTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.run=self.root/"run";self.run.mkdir()
        self.src=self.root/"field.png";Image.fromarray(np.zeros((80,100,3),np.uint8)).save(self.src)
        self.folder=self.run/"001";self.folder.mkdir()
        mask=np.zeros((80,100),np.uint8);mask[10:20,10:20]=255
        Image.fromarray(mask).save(self.folder/"mask.png")
        Image.fromarray(np.zeros((80,100,3),np.uint8)).save(self.folder/"overlay.png")
        write_csv(self.folder/"objects.csv",[dict(id=1,x=15,y=15,radius_px=8)])
        self.row=dict(image="field.png",folder="001",status="OK",input_sha256=sha(self.src),estimated_count=1,positive_area_px2=100)
        write_csv(self.run/"summary.csv",[self.row])
        (self.run/"provenance.json").write_text(json.dumps({"algorithm":"migration"}),encoding="utf-8")
        self.c=Correction(self.src,self.run,self.row)
    def test_count_area_independent_and_undo(self):
        self.assertTrue(self.c.add_point(45,45))
        self.assertEqual(self.c.metrics()["estimated_count"],2)
        self.assertEqual(self.c.metrics()["positive_area_px2"],100)
        self.c.paint(45,45,1,True)
        self.assertEqual(self.c.metrics()["positive_area_px2"],105)
        self.c.delete_point(15,15)
        self.assertEqual(self.c.metrics()["estimated_count"],1)
        for _ in range(3):self.assertTrue(self.c.undo())
        self.assertEqual(self.c.metrics()["estimated_count"],1)
        self.assertEqual(self.c.metrics()["positive_area_px2"],100)
        self.assertFalse(self.c.undo())
    def test_save_derivative_and_tamper(self):
        old=sha(self.run/"summary.csv")
        self.c.paint(15,15,1,False)
        with self.assertRaises(ValueError):self.c.save("")
        out=self.c.save("Synthetic mask edit")
        self.assertTrue((out/"audit.json").exists())
        self.assertEqual(sha(self.run/"summary.csv"),old)
        with Image.open(out/"mask.png") as im:self.assertEqual(np.count_nonzero(np.asarray(im)),95)
        self.assertEqual(json.loads((out/"audit.json").read_text(encoding="utf-8"))["metrics"]["positive_area_px2"],95)
        Image.fromarray(np.ones((80,100,3),np.uint8)).save(self.src)
        with self.assertRaises(ValueError):self.c.save("tampered")
    def test_no_duplicate_and_bounds(self):
        self.assertFalse(self.c.add_point(15,15))
        self.assertFalse(self.c.delete_point(99,79))
        with self.assertRaises(ValueError):self.c.paint(-1,0,5,True)

    def test_bounded_undo_keeps_applied_audit(self):
        c=self.c;initial=c.mask.copy()
        for i in range(55):self.assertTrue(c.paint(50,50,2,i%2==0))
        self.assertEqual(len(c.actions),55);self.assertEqual(len(c.undo_stack),50)
        for _ in range(50):self.assertTrue(c.undo())
        self.assertFalse(c.undo());self.assertEqual(len(c.actions),5)
        expected=initial.copy();yy,xx=np.ogrid[:80,:100];expected[(xx-50)**2+(yy-50)**2<=4]=255
        self.assertTrue(np.array_equal(c.mask,expected))
        out=c.save("Synthetic bounded undo")
        self.assertEqual(len(json.loads((out/"audit.json").read_text(encoding="utf-8"))["actions"]),5)

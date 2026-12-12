import tempfile,unittest,zipfile,json,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
from engine import run_batch,sha
from nc_corrections import NCCorrection
from review_bundle import export_review,list_revisions

class ReviewBundleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.src=self.root/"private-group.png"
        a=np.zeros((850,850,3),np.uint8);y,x=np.ogrid[:850,:850];d=(x-400)**2+(y-400)**2
        a[d<75**2,1]=100;a[d<28**2,2]=150;a[d<75**2,0]=20;a[d<28**2,0]=80
        Image.fromarray(a).save(self.src)
        self.run,rows=run_batch("nc",[self.src],self.root/"out");self.row=rows[0]
    def test_manifest_and_privacy_names(self):
        p=export_review(self.src,self.run,"001",self.root/"review.zip","Check ROI")
        with zipfile.ZipFile(p) as z:
            m=json.loads(z.read("review-manifest.json"))
            for name,digest in m["files_sha256"].items():self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(),digest)
            self.assertIn("original/field.png",z.namelist())
            self.assertEqual(z.read("original/field.png"),self.src.read_bytes())
            self.assertNotIn(b"private-group",z.read("automatic/summary.csv"))
            self.assertFalse(m["includes_manual"])
        with self.assertRaises(FileExistsError):export_review(self.src,self.run,"001",p)
    def test_explicit_manual_revision(self):
        s=NCCorrection(self.src,self.run,self.row);s.remove(s.ids()[0])
        rev=s.save("Synthetic review")
        self.assertEqual(list_revisions(self.run,"001")[0]["id"],rev.name)
        p=export_review(self.src,self.run,"001",self.root/"manual.zip",revision=rev.name)
        with zipfile.ZipFile(p) as z:
            self.assertIn("manual/audit.json",z.namelist())
            self.assertTrue(json.loads(z.read("review-manifest.json"))["includes_manual"])
        with self.assertRaises(ValueError):export_review(self.src,self.run,"001",self.root/"bad.zip",revision="../bad")
    def test_source_tamper_blocks_export(self):
        (self.run/"source_snapshot"/"engine.py").write_text("changed")
        with self.assertRaises(ValueError):export_review(self.src,self.run,"001",self.root/"bad.zip")

    def test_legacy_windows_audit_paths(self):
        s=NCCorrection(self.src,self.run,self.row);s.remove(s.ids()[0])
        rev=s.save("Legacy path test")
        p=rev/"audit.json";a=json.loads(p.read_text(encoding="utf-8"))
        a["automatic_files_sha256"]={k.replace("/","\\"):v for k,v in a["automatic_files_sha256"].items()}
        p.write_text(json.dumps(a),encoding="utf-8")
        self.assertTrue(export_review(self.src,self.run,"001",self.root/"legacy.zip",revision=rev.name).is_file())
        # Ambiguous duplicate normalized paths are rejected.
        a["automatic_files_sha256"]["001/mask.png"]=a["automatic_files_sha256"]["001\\mask.png"]
        p.write_text(json.dumps(a),encoding="utf-8")
        with self.assertRaises(ValueError):export_review(self.src,self.run,"001",self.root/"duplicate.zip",revision=rev.name)

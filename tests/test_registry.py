import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from registry import Registry, inspect_bundle

class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.r=Registry(self.root/"registry")
        self.pid=self.r.capture("nc")
        self.evidence=self.root/"qc.txt"
        self.evidence.write_text("Synthetic workflow test only, not biological validation",encoding="utf-8")

    def freeze(self):
        self.r.freeze(self.pid,self.evidence,"Synthetic workflow test only")
        self.r.activate(self.pid)

    def test_capture_stable_and_unfrozen(self):
        self.assertEqual(self.pid,self.r.capture("nc"))
        self.assertEqual(len(self.r.list()),1)
        with self.assertRaises(ValueError): self.r.activate(self.pid)
        with self.assertRaises(ValueError): self.r.freeze(self.pid,self.evidence,"")

    def test_quarantine(self):
        path=self.root/"nc.zip"
        self.r.export(self.pid,path)
        other=Registry(self.root/"other")
        pid=other.import_bundle(path)
        self.assertEqual(pid,self.pid)
        self.assertFalse(other.get(pid)["trusted"])
        with self.assertRaises(ValueError): other.freeze(pid,self.evidence,"review")

    def test_tamper_and_extra_entries(self):
        blob=self.r.get(self.pid)["archive"]
        for extra in (False,True):
            out=io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(blob)) as z, zipfile.ZipFile(out,"w") as w:
                for name in z.namelist():
                    data=z.read(name)
                    if not extra and name=="engine.py": data+=b"\n# tampered"
                    w.writestr(name,data)
                if extra: w.writestr("../escape.py","bad")
            with self.assertRaises(ValueError): inspect_bundle(out.getvalue())

    def test_lock_and_immutable_freeze(self):
        self.freeze()
        with self.assertRaises(ValueError): self.r.freeze(self.pid,self.evidence,"again")
        project=self.root/"experiment"
        lock=self.r.lock_project(project,"nc")
        self.assertEqual(lock,self.r.lock_project(project,"nc"))
        other=self.r.capture("ihc")
        self.r.freeze(other,self.evidence,"Synthetic workflow test only")
        self.r.activate(other)
        with self.assertRaises(ValueError): self.r.lock_project(project,"ihc")
        self.assertEqual(self.r.project_lock(project)["package_id"],self.pid)

    def test_frozen_end_to_end(self):
        self.freeze()
        project=self.root/"experiment"
        self.r.lock_project(project,"nc")
        path=self.root/"empty.png"
        Image.fromarray(np.zeros((850,850,3),np.uint8)).save(path)
        root,rows=self.r.run_project(project,[path])
        self.assertEqual(rows[0]["status"],"OK")
        self.assertEqual(rows[0]["n_nuclei"],"0")
        self.assertEqual(rows[0]["mean_cell_NC"],"")
        self.assertTrue((root/"001"/"overlay.png").exists())
        self.assertTrue((root/"provenance.json").exists())
        self.assertEqual(json.loads((root.parent/"algorithm-lock.json").read_text())["package_id"],self.pid)


    def test_same_kind_rollback_preserves_project(self):
        from registry import build_bundle
        from algorithms.seed import CATALOG
        import shutil
        self.freeze()
        first=self.root/"first"
        self.r.lock_project(first,"nc")
        # Only a harmless comment differs; exercises distinct code fingerprints.
        source=self.root/"fixture_source"
        source.mkdir()
        source_root=Path(__file__).resolve().parents[1]
        shutil.copytree(source_root/"algorithms",source/"algorithms")
        shutil.copyfile(source_root/"engine.py",source/"engine.py")
        with (source/"engine.py").open("a",encoding="utf-8") as f: f.write("\n# test snapshot revision\n")
        newer=self.r._register(build_bundle("nc",CATALOG["nc"],source),trusted=True)
        self.assertNotEqual(self.pid,newer)
        self.r.freeze(newer,self.evidence,"Synthetic second version")
        self.r.activate(newer)
        second=self.root/"second"
        self.r.lock_project(second,"nc")
        with self.assertRaises(ValueError): self.r.lock_project(first,"nc",newer)
        self.r.activate(self.pid)
        third=self.root/"third"
        self.r.lock_project(third,"nc")
        self.assertEqual(self.r.project_lock(first)["package_id"],self.pid)
        self.assertEqual(self.r.project_lock(second)["package_id"],newer)
        self.assertEqual(self.r.project_lock(third)["package_id"],self.pid)

    def test_environment_mismatch_rejected(self):
        from unittest.mock import patch
        self.freeze()
        project=self.root/"locked"
        self.r.lock_project(project,"nc")
        with patch("registry.environment",return_value={"python":"different"}):
            with self.assertRaisesRegex(ValueError,"运行"):
                self.r.run_project(project,[self.root/"unused.png"])
        self.assertFalse((project/"runs").exists())


if __name__=="__main__":
    unittest.main()

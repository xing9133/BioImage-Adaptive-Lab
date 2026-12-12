import tempfile,unittest,zipfile,io,json
from pathlib import Path
from registry import Registry,digest
from extension_review import inspect_external,import_external,get_external,export_audit

def bundle(src,extra=False,bad_hash=False):
    raw=src.encode()
    m={"schema":1,"algorithm_id":"bodipy_droplets","name":"BODIPY候选","version":"0.1","input":"rgb8_array_v1",
       "metrics":{"area":"px2"},"dependencies":["numpy"],"scope":"candidate only","source_sha256":"bad" if bad_hash else digest(raw)}
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z:
        z.writestr("manifest.json",json.dumps(m));z.writestr("algorithm.py",raw);z.writestr("README.md","candidate")
        if extra:z.writestr("../outside.py","bad")
    return b.getvalue()

class ExtensionTests(unittest.TestCase):
    def test_never_executes_top_level(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);r=Registry(root/"db");marker=root/"marker"
            src="from pathlib import Path\nPath("+repr(str(marker))+").write_text('never')\ndef analyze(image, params):\n    return {}\n"
            p=root/"new.zip";p.write_bytes(bundle(src))
            report=import_external(r,p)
            self.assertFalse(marker.exists());self.assertFalse(report["execution_allowed"])
            self.assertGreater(len(report["flags"]),0)
            self.assertEqual(get_external(r,report["id"])[1],src)
            self.assertTrue(export_audit(r,report["id"],root/"audit.json","review only").is_file())
            self.assertEqual(r.list(),[])
    def test_clean_still_quarantined_and_bad_bundle_rejected(self):
        src="import numpy as np\ndef analyze(image, params):\n    return {}\n"
        r,_=inspect_external(bundle(src));self.assertEqual(r["flags"],[]);self.assertFalse(r["execution_allowed"])
        for blob in (bundle(src,extra=True),bundle(src,bad_hash=True),bundle("def analyze(x): pass")):
            with self.assertRaises(ValueError):inspect_external(blob)

import unittest,io,zipfile,json,tempfile,hashlib
from pathlib import Path
from research_stardist_cpu import unpack_model
class ModelArchiveTests(unittest.TestCase):
    def test_verified_archive_only(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr("config.json",json.dumps(dict(n_channel_in=3,n_dim=2)))
            z.writestr("thresholds.json",'{"prob":0.5,"nms":0.4}')
            z.writestr("weights_best.h5",b"\x89HDF\r\n\x1a\nfixture")
        blob=buf.getvalue()
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            with self.assertRaises(ValueError):unpack_model(blob,root/"bad")
            h=hashlib.sha256(blob).hexdigest()
            r=unpack_model(blob,root/"good",h)
            self.assertEqual(r["archive_sha256"],h)
            self.assertEqual(r["thresholds"]["prob"],.5)
            self.assertFalse((root/"bad").exists())

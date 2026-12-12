import tempfile,unittest,tarfile,io,json
from pathlib import Path
from runtime_backup import archive_identity
from registry import digest
class BackupTests(unittest.TestCase):
    def test_archive_contract(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"image.tar";c=b'{"config":{}}';ident="sha256:"+digest(c)
            def make(tags=None,extra=None):
                data={"manifest.json":json.dumps([dict(Config="config.json",RepoTags=tags,Layers=["layer.tar"])]).encode(),"config.json":c,"layer.tar":b"fixture"}
                if extra:data.update(extra)
                with tarfile.open(p,"w") as tar:
                    for n,b in data.items():
                        info=tarfile.TarInfo(n);info.size=len(b);tar.addfile(info,io.BytesIO(b))
            make();self.assertEqual(archive_identity(p,ident),ident)
            with self.assertRaises(ValueError):archive_identity(p,"sha256:"+"b"*64)
            make(["wrong:tag"])
            with self.assertRaises(ValueError):archive_identity(p,ident)
            make(extra={"../escape":b"x"})
            with self.assertRaises(ValueError):archive_identity(p,ident)

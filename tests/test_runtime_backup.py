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

    def test_oci_index_identity_and_layer_hash(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"oci.tar";files={}
            def blob(data,media):
                raw=data if isinstance(data,bytes) else json.dumps(data,separators=(",",":")).encode()
                h=digest(raw);files["blobs/sha256/"+h]=raw
                return dict(mediaType=media,digest="sha256:"+h,size=len(raw))
            config=blob({"config":{}},"application/vnd.oci.image.config.v1+json")
            layer=blob(b"fixture","application/vnd.oci.image.layer.v1.tar")
            manifest=blob(dict(config=config,layers=[layer]),"application/vnd.oci.image.manifest.v1+json")
            index=blob(dict(manifests=[manifest]),"application/vnd.oci.image.index.v1+json")
            files["index.json"]=json.dumps(dict(manifests=[index])).encode()
            files["manifest.json"]=json.dumps([dict(Config="blobs/sha256/"+config["digest"][7:],RepoTags=None,Layers=["blobs/sha256/"+layer["digest"][7:]])]).encode()
            def make():
                with tarfile.open(p,"w") as tar:
                    for name,b in files.items():
                        info=tarfile.TarInfo(name);info.size=len(b);tar.addfile(info,io.BytesIO(b))
            make();self.assertEqual(archive_identity(p,index["digest"]),index["digest"])
            self.assertEqual(archive_identity(p,config["digest"]),config["digest"])
            files["blobs/sha256/"+layer["digest"][7:]]=b"altered"
            make()
            with self.assertRaises(ValueError):archive_identity(p,index["digest"])

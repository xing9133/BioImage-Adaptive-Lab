import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from external_history import fork_previous
from external_runner import backend
from registry import Registry,canonical

class HistoryTests(unittest.TestCase):
    def test_fork_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);r=Registry(root/"db");old=root/"old";old.mkdir()
            first="a"*64;second="b"*64
            p=old/"external-lock.json";p.write_bytes(canonical(dict(schema=1,freeze_id=first)))
            before=p.read_bytes()
            def record(fid):return dict(freeze_id=fid,manifest=dict(algorithm_id="assay"))
            with patch("external_history.project_record",return_value=record(first)),patch("external_history.get_frozen",return_value=record(second)),patch("external_freeze.get_frozen",return_value=record(second)):
                new=fork_previous(r,old,root/"new",second)
                self.assertEqual(json.loads((new/"external-lock.json").read_text())["freeze_id"],second)
                self.assertTrue((new/"external-reanalysis.json").is_file())
                self.assertEqual(p.read_bytes(),before)
                with self.assertRaises(ValueError):fork_previous(r,old,new,second)
                with self.assertRaises(ValueError):fork_previous(r,old,old/"nested",second)
    def test_backend_exact_image_not_moving_tag(self):
        ident="sha256:"+"c"*64
        responses=[b"default",b'[{"Endpoints":{"docker":{"Host":"unix:///var/run/docker.sock"}}}]',b"linux",json.dumps([dict(Id=ident,Config={})]).encode()]
        with patch("external_runner.cli",side_effect=responses) as cli:
            self.assertEqual(backend(2,ident),(["--context","default"],ident))
            self.assertEqual(cli.call_args.args[0][-1],ident)
        with self.assertRaises(ValueError):backend(2,"latest")

import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
from registry import Registry,canonical
from external_freeze import freeze_external,lock_external,run_frozen_external,verify_trial
from engine import sha,write_csv

class FreezeTests(unittest.TestCase):
    def test_trial_integrity(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);r=Registry(root/"db");trial=root/"trial";trial.mkdir();f=trial/"001";f.mkdir()
            for name in ("mask.png","overlay.png","objects.csv"):(f/name).write_bytes(b"fixture")
            row=dict(field=1,status="OK",input_sha256="a"*64,mask_sha256=sha(f/"mask.png"),overlay_sha256=sha(f/"overlay.png"),objects_sha256=sha(f/"objects.csv"))
            write_csv(trial/"summary.csv",[row])
            m=dict(schema=1,package_id="b"*64,manifest={"name":"fixture"},status="COMPLETE",runner_image_id="sha256:"+"c"*64,params={},expected_fields=1,summary_sha256=sha(trial/"summary.csv"))
            (trial/"trial.json").write_bytes(canonical(m))
            with patch("external_freeze.get_external",return_value=({"manifest":m["manifest"],"flags":[]},"")),patch("external_freeze.backend",return_value=([],m["runner_image_id"])):
                fid=freeze_external(r,m["package_id"],trial/"trial.json","synthetic")
                project=root/"project";lock_external(r,fid,project)
                with patch("external_freeze.run_external",return_value=(None,[])) as run:
                    run_frozen_external(r,project,[])
                    self.assertEqual(run.call_args.kwargs["required_image"],m["runner_image_id"])
                (f/"mask.png").write_bytes(b"tampered")
                with self.assertRaises(ValueError):verify_trial(r,m["package_id"],trial/"trial.json")
                self.assertFalse(r.list())

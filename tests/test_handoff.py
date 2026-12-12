import tempfile,unittest,zipfile,json
from pathlib import Path
import numpy as np
from PIL import Image
from engine import run_batch
from registry import Registry
from proposals import register_proposal,make_proposal
from review_bundle import export_review

class HandoffTests(unittest.TestCase):
    def test_exact_baseline_in_one_zip(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);r=Registry(root/"db");p=root/"field.png"
            Image.fromarray(np.zeros((850,850,3),np.uint8)).save(p)
            run,_=run_batch("nc",[p],root/"out")
            z=export_review(p,run,"001",root/"review.zip",registry=r)
            with zipfile.ZipFile(z) as f:
                d=json.loads(f.read("algorithm-proposal.json"))
                self.assertEqual(d["base_package_id"],r.capture("nc"))
                self.assertEqual(d["changes"],{})
                self.assertIn("dapi_threshold",json.loads(f.read("allowed-parameters.json")))
            pid=register_proposal(r,make_proposal(r,"nc",{"dapi_threshold":35},"synthetic"))
            trial,_=r.run_trial(pid,[p],root/"trial")
            z=export_review(p,trial,"001",root/"trial.zip",registry=r)
            with zipfile.ZipFile(z) as f:self.assertEqual(json.loads(f.read("algorithm-proposal.json"))["base_package_id"],pid)
    def test_no_incorrect_template_for_legacy(self):
        from handoff import compatible_template
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);r=Registry(root/"db");p=root/"field.png"
            Image.fromarray(np.zeros((850,850,3),np.uint8)).save(p)
            run,_=run_batch("nc",[p],root/"out")
            prov=json.loads((run/"provenance.json").read_text(encoding="utf-8"));prov["version"]="legacy"
            d,reason=compatible_template(r,run,prov)
            self.assertIsNone(d)

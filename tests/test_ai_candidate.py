import unittest,tempfile,json,zipfile
from pathlib import Path
from ai_candidate import text_prompt,build_candidate,save_candidate

class AICandidateTests(unittest.TestCase):
    def fixture(self):
        return dict(manifest=dict(schema=1,algorithm_id="test_area",name="Area",version="1",input="rgb8_array_v1",metrics={"area":"px2"},dependencies=["numpy"],scope="synthetic"),
                    source="import numpy as np\ndef analyze(image, params):\n    a=(image[:,:,0]>30).astype(np.uint8)*255\n    return dict(summary={'area':int((a>0).sum())},objects=[],mask=a)\n",readme="Candidate only")
    def test_package_and_no_execution(self):
        data=self.fixture()
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"candidate.zip";r=save_candidate(json.dumps(data),{"area":"px2"},p)
            self.assertEqual(r["status"],"QUARANTINED");self.assertFalse(r["execution_allowed"])
            with zipfile.ZipFile(p) as z:self.assertEqual(z.read("algorithm.py").decode(),data["source"])
            with self.assertRaises(FileExistsError):save_candidate(json.dumps(data),{"area":"px2"},p)
        with self.assertRaises(ValueError):build_candidate(json.dumps(data),{"area":"um2"})
        with self.assertRaises(ValueError):build_candidate("{}",{})
        with self.assertRaises(ValueError):build_candidate("not JSON",{"area":"px2"})
    def test_unconfirmed_need(self):
        self.assertIn("不要生成候选源码",text_prompt({"metric_contract_confirmed":False,"metrics":{}},"protocol"))
        self.assertIn("纯JSON",text_prompt({"metric_contract_confirmed":True,"metrics":{"area":{"unit":"px2"}}},"protocol"))
    def test_flagged_candidate_is_not_executed(self):
        data=self.fixture();data["source"]="import os\ndef analyze(image, params):\n    return {}\n"
        _,report=build_candidate(json.dumps(data),{"area":"px2"})
        self.assertTrue(report["flags"]);self.assertFalse(report["execution_allowed"])

    def test_parent_identity(self):
        from registry import digest
        data=self.fixture()
        parent=dict(data["manifest"],source_sha256=digest(data["source"].encode()))
        with self.assertRaises(ValueError):build_candidate(json.dumps(data),{"area":"px2"},parent)
        data["manifest"]["version"]="2"
        with self.assertRaises(ValueError):build_candidate(json.dumps(data),{"area":"px2"},parent)
        data["source"]+="\n# candidate change\n"
        _,report=build_candidate(json.dumps(data),{"area":"px2"},parent)
        self.assertEqual(report["manifest"]["version"],"2")
        data["manifest"]["algorithm_id"]="other"
        with self.assertRaises(ValueError):build_candidate(json.dumps(data),{"area":"px2"},parent)

import tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from registry import Registry,inspect_bundle
from proposals import register_proposal,make_proposal,validate_changes
from algorithms.seed import NC,TRANSWELL,nc

class ProposalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.r=Registry(self.root/"registry")
    def test_invalid_data(self):
        for c in ({"dapi_threshold":True},{"dapi_threshold":"50"},{"bad":1},{"cytoplasm_outer":2},{"dapi_threshold":25}):
            with self.assertRaises(ValueError):validate_changes("nc",NC,c)
        with self.assertRaises(ValueError):validate_changes("migration",TRANSWELL,{"opening_kernel":8})
    def test_default_and_explicit_match(self):
        a=np.zeros((850,850,3),np.uint8);y,x=np.ogrid[:850,:850];d=(x-400)**2+(y-400)**2
        a[d<75**2,1]=100;a[d<28**2,2]=150;a[d<75**2,0]=20;a[d<28**2,0]=80
        base=nc(a);same=nc(a,params=dict(NC))
        self.assertEqual(base[:2],same[:2]);self.assertTrue(np.array_equal(base[2],same[2]))
        self.assertGreater(base[0]["n_nuclei"],0)
        self.assertEqual(nc(a,params=dict(NC,dapi_threshold=200))[0]["n_nuclei"],0)
    def test_trial_runs_effective_parameters(self):
        p=self.root/"image.png";a=np.zeros((850,850,3),np.uint8);y,x=np.ogrid[:850,:850];d=(x-400)**2+(y-400)**2
        a[d<75**2,1]=100;a[d<28**2,2]=150;a[d<75**2,0]=20;a[d<28**2,0]=80
        Image.fromarray(a).save(p)
        proposal=make_proposal(self.r,"nc",{"dapi_threshold":200},"synthetic test")
        pid=register_proposal(self.r,proposal)
        self.assertFalse(self.r.get(pid)["frozen"])
        with self.assertRaises(ValueError):self.r.activate(pid)
        _,base=self.r.run_trial(proposal["base_package_id"],[p],self.root/"trial")
        _,candidate=self.r.run_trial(pid,[p],self.root/"trial")
        self.assertEqual(base[0]["n_nuclei"],"1");self.assertEqual(candidate[0]["n_nuclei"],"0")
        # Subsequent proposal can start from a locally generated variant.
        next_id=register_proposal(self.r,make_proposal(self.r,"nc",{"dapi_threshold":180},"second",pid))
        self.assertNotEqual(next_id,pid)
    def test_quarantined_code_not_executed(self):
        pid=self.r.capture("nc");path=self.root/"package.zip";self.r.export(pid,path)
        other=Registry(self.root/"other");qid=other.import_bundle(path)
        with self.assertRaises(ValueError):other.run_trial(qid,[],self.root/"trial")

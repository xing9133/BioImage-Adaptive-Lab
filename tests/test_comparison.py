import tempfile,unittest,json
from pathlib import Path
import numpy as np
from PIL import Image
from registry import Registry
from proposals import register_proposal,make_proposal
from comparison import compare,dice

class ComparisonTests(unittest.TestCase):
    def test_dice_empty_is_missing(self):
        self.assertIsNone(dice([0,0],[0,0]))
        self.assertEqual(dice([1,0],[1,0]),1)
        self.assertEqual(dice([1,0],[0,1]),0)
    def test_comparison_reports_effect_not_accuracy(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);r=Registry(root/"registry");p=root/"image.png"
            a=np.zeros((850,850,3),np.uint8);y,x=np.ogrid[:850,:850];d=(x-400)**2+(y-400)**2
            a[d<75**2,1]=100;a[d<28**2,2]=150;a[d<75**2,0]=20;a[d<28**2,0]=80
            Image.fromarray(a).save(p)
            proposal=make_proposal(r,"nc",{"dapi_threshold":200},"synthetic")
            pid=register_proposal(r,proposal)
            with self.assertRaises(ValueError):compare(r,pid,[p,p],root/"dup")
            out,rows,old,new=compare(r,pid,[p],root/"trial")
            self.assertEqual(rows[0]["delta_n_nuclei"],-1)
            self.assertEqual(rows[0]["nuclear_mask_dice"],0)
            report=json.loads((out/"comparison.json").read_text(encoding="utf-8"))
            self.assertTrue(report["complete"]);self.assertFalse(report["accuracy_certified"])
            self.assertEqual(report["candidate_package_id"],pid)
            self.assertFalse(r.get(pid)["frozen"])
            fake=root/"note.txt";fake.write_text("not a comparison report",encoding="utf-8")
            with self.assertRaises(ValueError):r.freeze(pid,fake,"synthetic")
            report_path=out/"comparison.json"
            r.freeze(pid,report_path,"Synthetic workflow test, not an accuracy assessment")
            r.activate(pid)
            self.assertEqual(r.active("nc"),pid)
            project=root/"locked";r.lock_project(project,"nc")
            _,locked=r.run_project(project,[p]);self.assertEqual(locked[0]["n_nuclei"],"0")

import tempfile,unittest,json
from pathlib import Path
import numpy as np
from PIL import Image
from registry import Registry
from proposals import register_proposal,make_proposal
from comparison import compare
from validation import pixel_scores,point_scores,reference_template,seal_reference,validate_reference

class ValidationTests(unittest.TestCase):
    def test_pixel_and_point_metrics(self):
        p=np.array([1,1,0],bool);r=np.array([1,0,1],bool)
        self.assertEqual(pixel_scores(p,r)["dice"],.5)
        self.assertIsNone(pixel_scores(~p&False,~r&False)["dice"])
        a=np.array([[0.,0.],[2.,0.]])
        b=np.array([[1.,0.],[3.,0.]])
        self.assertEqual(point_scores(a,b,1)["tp"],2)
        self.assertEqual(point_scores(a,b[:1],1)["fp"],1)
    def test_reference_hash_and_scoring(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);reg=Registry(root/"db");p=root/"field.png"
            a=np.zeros((850,850,3),np.uint8);y,x=np.ogrid[:850,:850];d=(x-400)**2+(y-400)**2
            a[d<75**2,1]=100;a[d<28**2,2]=150;a[d<75**2,0]=20;a[d<28**2,0]=80
            Image.fromarray(a).save(p)
            pid=register_proposal(reg,make_proposal(reg,"nc",{"dapi_threshold":200},"synthetic test"))
            out,rows,old,new=compare(reg,pid,[p],root/"compare")
            report=out/"comparison.json";draft=root/"draft.json"
            reference_template(reg,pid,report,draft)
            m=json.loads(draft.read_text(encoding="utf-8"));m.update(reviewer="Synthetic fixture",protocol="Analytic disks",independent_of_predictions=True)
            draft.write_text(json.dumps(m),encoding="utf-8")
            folder=root/"001";folder.mkdir()
            Image.fromarray(((d<28**2)*255).astype(np.uint8)).save(folder/"nucleus.png")
            Image.fromarray((((d>=33**2)&(d<60**2))*255).astype(np.uint8)).save(folder/"cytoplasm.png")
            sealed=seal_reference(draft,root/"sealed.json")
            result,s=validate_reference(reg,pid,report,sealed,root/"validation")
            self.assertFalse(s["accuracy_certified"])
            self.assertEqual(s["means"]["candidate_nucleus_dice"]["mean"],0)
            self.assertGreater(s["means"]["baseline_nucleus_dice"]["mean"],0)
            Image.fromarray(np.zeros((850,850),np.uint8)).save(folder/"nucleus.png")
            with self.assertRaises(ValueError):validate_reference(reg,pid,report,sealed,root/"invalid")

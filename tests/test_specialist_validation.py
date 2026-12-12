import tempfile,unittest,json
from pathlib import Path
import numpy as np
from PIL import Image
from specialist_local import run_local
from specialist_validation import make_template,seal,score
from registry import canonical
from engine import write_csv

class SpecialistValidationTests(unittest.TestCase):
    def test_independent_mask_scoring(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"source.png";a=np.zeros((16,16,3),np.uint8);a[2:6,2:6,1]=100
            Image.fromarray(a).save(p)
            out,rows=run_local("fluorescence_mfi",[p],root,dict(channel=1,threshold=50,background=0))
            draft=make_template(out,root/"draft.json")
            ref=json.loads(draft.read_text(encoding="utf-8"));ref.update(reviewer="synthetic",protocol="analytic fixture",independent_of_predictions=True,held_out_from_tuning=True)
            draft.write_bytes(canonical(ref));(root/"001").mkdir()
            truth=np.zeros((16,16),np.uint8);truth[2:6,2:5]=255
            Image.fromarray(truth).save(root/"001/positive.png")
            sealed=seal(draft,root/"sealed.json");report=score(out,{"001":p},sealed,root)[1]
            self.assertAlmostEqual(report["means"]["positive_dice"]["mean"],24/28)
            self.assertEqual(report["means"]["positive_precision"]["mean"],.75)
            self.assertFalse(report["accuracy_certified"])
            Image.fromarray(truth+1).save(root/"001/positive.png")
            with self.assertRaises(ValueError):score(out,{"001":p},sealed,root)
    def test_bodipy_points(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"source.png";a=np.zeros((32,32,3),np.uint8);a[2:5,2:5,1]=100
            Image.fromarray(a).save(p)
            out,rows=run_local("bodipy_droplets",[p],root,dict(channel=1,threshold=50,min_area=1,max_area=5000,smooth_sigma=0,split=0,peak_distance=3))
            draft=make_template(out,root/"draft.json")
            ref=json.loads(draft.read_text(encoding="utf-8"));ref.update(reviewer="synthetic",protocol="analytic fixture",independent_of_predictions=True,held_out_from_tuning=True,point_tolerance_px=1)
            draft.write_bytes(canonical(ref));(root/"001").mkdir()
            truth=np.zeros((32,32),np.uint8);truth[2:5,2:5]=255
            Image.fromarray(truth).save(root/"001/droplet_foreground.png")
            write_csv(root/"001/droplet_centers.csv",[dict(x=3,y=3)])
            sealed=seal(draft,root/"sealed.json");report=score(out,{"001":p},sealed,root)[1]
            self.assertEqual(report["means"]["droplet_centers_f1"]["mean"],1)

import tempfile,unittest,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from specialist_local import run_local
from specialist_instance_correction import InstanceCorrection
from specialist_selection import export_selected,export_review_selected
from specialist_instance_measure import measure_instances
from engine import sha
from review_bundle import read_rows

class InstanceTests(unittest.TestCase):
    def test_bodipy_split_merge_undo_export(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"field.png";a=np.zeros((32,32,3),np.uint8);a[10:15,10:20,1]=100
            Image.fromarray(a).save(p)
            params=dict(threshold=50,channel=1,min_area=1,max_area=5000,smooth_sigma=0,split=0,peak_distance=3)
            out,rows=run_local("bodipy_droplets",[p],root,params)
            self.assertEqual(rows[0]["status"],"OK",rows)
            before=sha(out/"001/instances.npy");c=InstanceCorrection(p,out,rows[0])
            self.assertEqual(c.remeasure()[0]["droplet_count"],1)
            ident=c.pixel(11,12);c.split(ident,(11,12),(18,12))
            self.assertEqual(c.remeasure()[0]["droplet_count"],2)
            self.assertEqual(c.remeasure()[0]["positive_area_px2"],50)
            other=next(iter(c.ids()-{ident}));c.merge(ident,other)
            self.assertEqual(c.remeasure()[0]["droplet_count"],1)
            c.undo();rev=c.save("Synthetic split")
            self.assertEqual(sha(out/"001/instances.npy"),before)
            export_selected(out,{"001":p},{"001":rev.name},root/"selected.csv")
            self.assertEqual(read_rows(root/"selected.csv")[0]["droplet_count"],"2")
            export_review_selected(p,out,"001",root/"review.zip",revision=rev.name)
            with zipfile.ZipFile(root/"review.zip") as z:
                self.assertIn("automatic/instances.npy",z.namelist());self.assertIn("manual/instances.npy",z.namelist())
            (rev/"instances.npy").write_bytes(b"changed")
            with self.assertRaises(ValueError):export_selected(out,{"001":p},{"001":rev.name},root/"bad.csv")
    def test_ihc_negative_and_positive_classification(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"field.png";a=np.full((80,80,3),255,np.uint8);a[15:25,15:25]=[100,60,30];a[50:60,50:60]=[80,50,120]
            Image.fromarray(a).save(p)
            params=dict(dab_threshold=2,min_area=20,max_area=700,min_distance=4,max_eccentricity=.98)
            out,rows=run_local("ihc_nuclear",[p],root,params)
            self.assertEqual(rows[0]["status"],"OK",rows)
            c=InstanceCorrection(p,out,rows[0]);s,objects,mask=c.remeasure()
            self.assertEqual(s["positive_nuclei"],0);self.assertGreaterEqual(s["total_nuclei"],2)
            ident=objects[0]["id"];c.classify(ident,1);new,rs,mask=c.remeasure()
            self.assertEqual(new["positive_nuclei"],1)
            self.assertEqual(new["total_nuclei"],s["total_nuclei"])
            self.assertEqual(new["mean_nuclear_dab"],s["mean_nuclear_dab"])
            self.assertTrue(mask.any());self.assertEqual(rs[0]["manual_classification"],1)
            c.classify(ident,None);self.assertEqual(c.remeasure()[0]["positive_nuclei"],0)
            c.remove(ident);self.assertEqual(c.remeasure()[0]["total_nuclei"],s["total_nuclei"]-1)
    def test_disconnected_id_rejected(self):
        a=np.zeros((12,12,3),np.uint8);z=np.zeros((12,12),np.int32);z[1,1]=z[9,9]=1
        with self.assertRaises(ValueError):measure_instances("bodipy_droplets",a,z,{"channel":1})

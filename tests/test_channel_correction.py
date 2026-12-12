import tempfile,unittest,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from specialist_local import run_local
from specialist_channel_correction import ChannelCorrection
from specialist_selection import export_selected,export_review_selected
from review_bundle import read_rows
from engine import sha

class ChannelTests(unittest.TestCase):
    def test_lc3_classification_and_green_edit(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"field.png";a=np.zeros((32,32,3),np.uint8)
            a[3:6,3:6,0:2]=100;a[10:13,10:13,0]=100;a[20:23,20:23,1]=100
            Image.fromarray(a).save(p)
            params=dict(red_channel=0,green_channel=1,red_threshold=50,green_threshold=50,min_area=3,max_area=100,overlap_fraction=.5)
            out,rows=run_local("tandem_lc3",[p],root,params)
            self.assertEqual(rows[0]["status"],"OK",rows)
            c=ChannelCorrection(p,out,rows[0]);s,objects,_=c.remeasure()
            self.assertEqual(s["dual_positive_puncta"],1)
            ident=c.pixel(0,11,11);c.classify(ident,1)
            new,rs,_=c.remeasure();self.assertEqual(new["dual_positive_puncta"],2)
            self.assertEqual(new["red_puncta"],2)
            self.assertEqual(rs[1]["green_overlap_fraction"],objects[1]["green_overlap_fraction"])
            c.remove(1,c.pixel(1,4,4));self.assertEqual(c.remeasure()[0]["dual_positive_puncta"],0)
            self.assertTrue(c.undo());self.assertEqual(c.remeasure()[0]["dual_positive_puncta"],2)
            before=sha(out/"001/channels.npy");rev=c.save("Synthetic classification")
            self.assertEqual(sha(out/"001/channels.npy"),before)
            export_selected(out,{"001":p},{"001":rev.name},root/"selected.csv")
            self.assertEqual(read_rows(root/"selected.csv")[0]["dual_positive_puncta"],"2")
            export_review_selected(p,out,"001",root/"review.zip",revision=rev.name)
            with zipfile.ZipFile(root/"review.zip") as z:
                self.assertIn("automatic/channels.npy",z.namelist());self.assertIn("manual/channels.npy",z.namelist())
            (rev/"channels.npy").write_bytes(b"bad")
            with self.assertRaises(ValueError):export_selected(out,{"001":p},{"001":rev.name},root/"bad.csv")
    def test_independent_tissue_masks(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"field.png";a=np.zeros((16,16,3),np.uint8);a[2:6,2:6,1]=100;a[2:6,2:6,0]=80
            Image.fromarray(a).save(p)
            params=dict(channel_a=1,channel_b=0,threshold_a=50,threshold_b=50,min_area_a=1,min_area_b=1,background_a=0,background_b=0)
            out,rows=run_local("tissue_dual",[p],root,params)
            c=ChannelCorrection(p,out,rows[0]);c.brush(0,1,3,3,1,False)
            s,_,_=c.remeasure()
            self.assertEqual((s["a_area_px2"],s["b_area_px2"],s["overlap_area_px2"]),(11,16,11))
            self.assertEqual(s["overlap_percent_a"],100)
            self.assertEqual(s["overlap_percent_b"],68.75)
            self.assertEqual(s["b_mfi_in_a"],80)
            self.assertTrue(c.undo())
            self.assertEqual(c.remeasure()[0]["overlap_area_px2"],16)

    def test_split_merge_keeps_other_channel(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"field.png";a=np.zeros((32,32,3),np.uint8)
            a[10:15,10:20,0]=100;a[10:15,10:15,1]=100
            Image.fromarray(a).save(p)
            params=dict(red_channel=0,green_channel=1,red_threshold=50,green_threshold=50,min_area=3,max_area=100,overlap_fraction=.5)
            out,rows=run_local("tandem_lc3",[p],root,params)
            c=ChannelCorrection(p,out,rows[0]);green=c.channels[1].copy();ident=c.pixel(0,11,12)
            c.split(0,ident,(11,12),(18,12))
            s,_,_=c.remeasure();self.assertEqual(s["red_puncta"],2);self.assertEqual(s["red_puncta_area_px2"],50)
            self.assertTrue(np.array_equal(green,c.channels[1]))
            other=next(iter(c.ids(0)-{ident}));c.merge(0,ident,other)
            self.assertEqual(c.remeasure()[0]["red_puncta"],1)
            self.assertTrue(c.undo());self.assertEqual(c.remeasure()[0]["red_puncta"],2)

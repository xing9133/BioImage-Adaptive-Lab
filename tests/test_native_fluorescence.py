import tempfile,unittest
from pathlib import Path
import numpy as np,tifffile
from PIL import Image
from native_fluorescence import read_plane,measure_native,run_native,verify_native,display_plane
from historical_candidates import register_history
from registry import Registry

def settings(n=1,d=None):
    return dict(channels={k:dict(name=k,threshold=1000,background=100,min_area=1) for k in "ABC"[:n]},droplets=d,registered=n>1)

class NativeTests(unittest.TestCase):
    def test_16_bit_and_independent_channels(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);a=np.array([[0,2000],[4000,65535]],np.uint16);b=np.array([[5000,3000],[0,0]],np.uint16)
            p=root/"A.tif";q=root/"B.tif";tifffile.imwrite(p,a,metadata={"axes":"YX"});tifffile.imwrite(q,b,metadata={"axes":"YX"})
            x,h=read_plane(p);self.assertTrue(np.array_equal(x,a));self.assertEqual(x.dtype,np.uint16)
            out,rows=run_native([dict(A=p,B=q)],settings(2),root)
            r=rows[0];self.assertEqual(r["status"],"OK");self.assertEqual(r["A_field_mfi_raw"],71535/4)
            self.assertEqual(r["A_positive_area_px2"],3);self.assertEqual(r["AB_overlap_px2"],1)
            self.assertEqual(r["AB_overlap_percent_of_B"],50)
            self.assertEqual(r["AB_B_mfi_in_A"],1000)
            self.assertEqual(r["A_saturation_percent"],25)
            self.assertEqual(display_plane(a)[1,1],255)
            self.assertEqual(verify_native(out,[dict(A=p,B=q)])[0]["status"],"COMPLETE")
            (out/"001/A-mask.png").write_bytes(b"tamper")
            with self.assertRaises(ValueError):verify_native(out,[dict(A=p,B=q)])
    def test_8bit_and_16bit_drop_native(self):
        a=np.zeros((16,16),np.uint16);a[2:5,2:5]=4000;a[9:12,9:12]=8000
        s=settings(d=dict(max_area=100,split=False,peak_distance=3))
        m,ms,obj,z=measure_native(dict(A=a),s)
        self.assertEqual(m["droplet_count"],2);self.assertEqual(m["A_positive_mfi_raw"],6000);self.assertEqual(z.dtype,np.int32)
        s8=settings();s8["channels"]["A"].update(threshold=20,background=5)
        b=np.array([[10,30],[0,255]],np.uint8)
        self.assertEqual(measure_native(dict(A=b),s8)[0]["A_field_mfi_raw"],73.75)
    def test_strict_plane_and_alignment(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"z.tif";tifffile.imwrite(p,np.zeros((2,8,8),np.uint16),metadata={"axes":"ZYX"})
            with self.assertRaises(ValueError):read_plane(p)
            p=Path(t)/"a.png";Image.fromarray(np.zeros((8,8),np.uint8)).save(p);self.assertEqual(read_plane(p)[0].dtype,np.uint8)
            with self.assertRaises(ValueError):measure_native(dict(A=np.zeros((8,8),np.uint16),B=np.zeros((9,8),np.uint16)),settings(2))
            s=settings(2);s["registered"]=False
            with self.assertRaises(ValueError):measure_native(dict(A=np.zeros((8,8),np.uint16),B=np.zeros((8,8),np.uint16)),s)
    def test_history_candidate_no_freeze(self):
        with tempfile.TemporaryDirectory() as t:
            reg=Registry(Path(t)/"db");records,path=register_history(reg)
            self.assertEqual({x["kind"] for x in records},{"migration","invasion","nc"})
            self.assertTrue(path.is_file());self.assertEqual(register_history(reg)[1],path)
            for r in records:
                self.assertFalse(r["accuracy_certified"]);self.assertFalse(reg.get(r["package_id"])["frozen"])
                with self.assertRaises(ValueError):reg.active(r["kind"])

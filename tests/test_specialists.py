import unittest,tempfile
from pathlib import Path
import numpy as np
from specialists import ihc_nuclear,bodipy_droplets,ihc_dab_area
from specialist_packages import build,SPECS

class SpecialistTests(unittest.TestCase):
    def test_package_contract(self):
        with tempfile.TemporaryDirectory() as t:
            for k in SPECS:
                p=Path(t)/(k+".zip")
                report=build(k,p)
                self.assertFalse(report["flags"]);self.assertFalse(report["execution_allowed"])
                with self.assertRaises(FileExistsError):build(k,p)
    def test_bodipy_known_objects(self):
        a=np.zeros((64,64,3),np.uint8);a[5:10,5:10,1]=160;a[30:34,30:34,1]=200;a[0,0,1]=220
        result=bodipy_droplets.analyze(a,{"threshold":100})
        self.assertEqual(result["summary"]["droplet_count"],2)
        self.assertEqual(result["summary"]["positive_area_px2"],41)
        self.assertEqual(result["summary"]["integrated_intensity"],7200)
        self.assertEqual(int((result["mask"]>0).sum()),41)
        self.assertEqual(bodipy_droplets.analyze(a,{"threshold":100,"split":1})["summary"]["positive_area_px2"],41)
        with self.assertRaises(ValueError):bodipy_droplets.analyze(a,{})
        empty=bodipy_droplets.analyze(a,{"threshold":254})
        self.assertIsNone(empty["summary"]["mean_droplet_area_px2"])
    def test_ihc_empty_and_fixed_threshold(self):
        a=np.full((64,64,3),255,np.uint8)
        result=ihc_nuclear.analyze(a,{"dab_threshold":.01})
        self.assertEqual(result["summary"]["total_nuclei"],0)
        self.assertIsNone(result["summary"]["positive_percent"])
        a[20:28,20:28]=[100,60,30]
        result=ihc_nuclear.analyze(a,{"dab_threshold":0})
        self.assertGreater(result["summary"]["total_nuclei"],0)
        self.assertEqual(sum(r["positive"] for r in result["objects"]),result["summary"]["positive_nuclei"])
        with self.assertRaises(ValueError):ihc_nuclear.analyze(a,{})
    def test_dab_area_denominator(self):
        a=np.full((32,32,3),255,np.uint8);a[2:6,2:6]=[100,60,30]
        s=ihc_dab_area.analyze(a,{"dab_threshold":0,"tissue_threshold":.1})["summary"]
        self.assertEqual(s["tissue_area_px2"],16)
        self.assertEqual(s["positive_area_px2"],16)
        self.assertEqual(s["positive_percent_tissue"],100)
        self.assertAlmostEqual(s["dab_iod_proxy"]/16,s["dab_aod_proxy"])

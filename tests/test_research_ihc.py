import unittest
import numpy as np
from research_ihc_candidate import analyze_candidate,PARAMS,STRATEGIES

class ResearchIHCTests(unittest.TestCase):
    def test_blank(self):
        a=np.full((64,64,3),255,np.uint8)
        for method in STRATEGIES:
            r=analyze_candidate(a,PARAMS,method)
            self.assertEqual(r["summary"]["total_nuclei"],0)
            self.assertIsNone(r["summary"]["positive_percent"])
    def test_separated_nuclei_and_determinism(self):
        a=np.full((80,80,3),255,np.uint8)
        yy,xx=np.ogrid[:80,:80]
        a[(yy-20)**2+(xx-20)**2<=36]=[65,35,100]
        a[(yy-55)**2+(xx-55)**2<=36]=[100,65,30]
        for method in STRATEGIES:
            r=analyze_candidate(a,PARAMS,method)
            self.assertEqual(r["summary"]["total_nuclei"],2)
            self.assertEqual(r["instances"].dtype,np.int32)
            self.assertEqual(set(np.unique(r["instances"])),{0,1,2})
            self.assertTrue(np.array_equal(r["instances"],analyze_candidate(a,PARAMS,method)["instances"]))
            self.assertEqual(sum(x["area_px2"] for x in r["objects"]),int((r["instances"]>0).sum()))
    def test_invalid(self):
        a=np.zeros((32,32,3),np.uint8)
        for method in STRATEGIES:
            with self.assertRaises(ValueError):analyze_candidate(a,dict(PARAMS,peak_prominence=float("nan")),method)

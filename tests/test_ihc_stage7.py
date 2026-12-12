import unittest
import numpy as np
from research_ihc_local import segment,METHODS
from benchmark_ihc_stage7 import split_ids,PILOT,evaluate

class Stage7IhcTests(unittest.TestCase):
    def test_split_stable_and_disjoint(self):
        ids=list(PILOT)+["fixture_"+str(i) for i in range(376)]
        a,b=split_ids(ids)
        self.assertEqual((len(a),len(b)),(12,12))
        self.assertEqual((a,b),split_ids(list(reversed(ids))))
        self.assertTrue(set(PILOT)<=set(a));self.assertFalse(set(a)&set(b))
        with self.assertRaises(ValueError):split_ids(ids[:-1])
    def test_blank_and_separate_nuclei(self):
        a=np.full((96,96,3),255,np.uint8)
        yy,xx=np.ogrid[:96,:96]
        for method in METHODS:
            self.assertFalse(segment(a,method).any())
        a[(yy-25)**2+(xx-25)**2<=36]=[55,40,90]
        a[(yy-65)**2+(xx-65)**2<=49]=[100,60,30]
        for method in METHODS:
            z=segment(a,method)
            self.assertEqual(z.dtype,np.int32)
            self.assertEqual(set(np.unique(z)),{0,1,2})
            self.assertTrue(np.array_equal(z,segment(a,method)))
            scores=evaluate(a,z,np.array([[25,25],[65,65]],float),method)
            self.assertEqual(scores["points_f1"],1)

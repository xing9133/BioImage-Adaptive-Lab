import unittest
import numpy as np
from algorithms.seed import NC,nc
from proposals import validate_changes

class StrategyTests(unittest.TestCase):
    def fixture(self):
        y,x=np.ogrid[:850,:850];a=np.zeros((850,850,3),np.uint8)
        for cx in (350,440):
            d=(x-cx)**2+(y-400)**2
            a[d<25**2,2]=180
            a[d<25**2,0]=80
        # An asymmetric green bridge and a detached patch.
        a[365:435,310:485,1]=80
        a[375:425,310:370,1]=180
        a[365:435,310:485,0]=20
        for cx in (350,440):a[(x-cx)**2+(y-400)**2<25**2,0]=80
        a[470:480,350:370,1]=100
        return a
    def test_default_and_legacy_strategy(self):
        a=self.fixture();legacy=dict(NC);legacy.pop("cytoplasm_strategy")
        old=nc(a,params=legacy);new=nc(a)
        self.assertEqual(old[:2],new[:2]);self.assertTrue(np.array_equal(old[2],new[2]))
    def test_watershed_regions_are_paired_disjoint(self):
        a=self.fixture();labels={}
        summary,rows,mask,_=nc(a,labels,dict(NC,cytoplasm_strategy=1))
        n,c=labels["nuclear_labels"],labels["cytoplasmic_labels"]
        self.assertGreater(summary["n_nuclei"],0)
        self.assertFalse(((n>0)&(c>0)).any())
        self.assertEqual(set(np.unique(n))-{0},set(np.unique(c))-{0})
        self.assertTrue(np.array_equal(mask[:,:,1]>0,c>0))
    def test_strategy_is_allowlisted(self):
        self.assertEqual(validate_changes("nc",NC,{"cytoplasm_strategy":1})["cytoplasm_strategy"],1)
        for v in (2,"watershed",True):
            with self.assertRaises(ValueError):validate_changes("nc",NC,{"cytoplasm_strategy":v})

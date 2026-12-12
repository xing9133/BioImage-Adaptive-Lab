import unittest
import numpy as np
from algorithms.seed import nc,transwell

class TestSeed(unittest.TestCase):
    def test_empty_nc(self):
        r,objects,mask,overlay=nc(np.zeros((850,850,3),np.uint8))
        self.assertEqual(r["n_nuclei"],0)
        self.assertIsNone(r["mean_cell_NC"])
        self.assertEqual(len(objects),0)
        self.assertFalse(mask.any())
    def test_nc_size_rejected(self):
        with self.assertRaises(ValueError): nc(np.zeros((32,32,3),np.uint8))
    def test_transwell_size_rejected(self):
        with self.assertRaises(ValueError): transwell(np.zeros((32,32,3),np.uint8))

if __name__=="__main__": unittest.main()

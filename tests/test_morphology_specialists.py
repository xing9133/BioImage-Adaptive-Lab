import unittest
import numpy as np
from specialists import tandem_lc3,mitochondria_network,microglia_morphology

class MorphologyTests(unittest.TestCase):
    def test_lc3_red_anchored_classes(self):
        a=np.zeros((32,32,3),np.uint8)
        a[3:6,3:6,0]=100;a[3:6,3:6,1]=100
        a[10:13,10:13,0]=100;a[20:23,20:23,1]=100
        p=dict(red_channel=0,green_channel=1,red_threshold=50,green_threshold=50,min_area=3,max_area=100,overlap_fraction=.5)
        r=tandem_lc3.analyze(a,p);s=r["summary"]
        self.assertEqual((s["red_puncta"],s["dual_positive_puncta"],s["red_only_classified"],s["green_unmatched_puncta"]),(2,1,1,1))
        self.assertEqual(s["red_puncta_area_px2"],18)
        self.assertEqual(s["red_only_percent"],50)
        self.assertIsNone(tandem_lc3.analyze(a,dict(p,red_threshold=200))["summary"]["dual_positive_percent"])
    def test_skeleton_line_and_junction(self):
        a=np.zeros((20,20,3),np.uint8);a[5,3:9,0]=100
        p=dict(channel=0,threshold=50,min_area=1,smooth_sigma=0)
        s=mitochondria_network.analyze(a,p)["summary"]
        self.assertEqual(s["skeleton_length_px"],5)
        self.assertEqual(s["endpoints"],2)
        self.assertEqual(s["network_components"],1)
        sk=np.zeros((20,20),bool);sk[5,3:10]=True;sk[5:10,6]=True
        s=mitochondria_network.skeleton_stats(sk)
        self.assertEqual(s["endpoints"],3);self.assertEqual(s["junction_clusters"],1)
        self.assertEqual(s["skeleton_length_px"],10)
    def test_microglia_single_cell_and_crop_guards(self):
        a=np.zeros((32,32,3),np.uint8);a[10:20,15,1]=100;a[15,10:21,1]=100
        p=dict(channel=1,threshold=50,min_area=1)
        r=microglia_morphology.analyze(a,p)
        self.assertEqual(r["summary"]["cell_area_px2"],20)
        self.assertEqual(r["summary"]["endpoints"],4)
        self.assertEqual(r["summary"]["junction_clusters"],1)
        a[2,2,1]=100
        with self.assertRaises(ValueError):microglia_morphology.analyze(a,p)
        a[2,2,1]=0;a[:11,15,1]=100
        with self.assertRaises(ValueError):microglia_morphology.analyze(a,p)

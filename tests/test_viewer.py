import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import unittest
import numpy as np
from PySide6.QtWidgets import QApplication
from viewer import ImagePane,channel_view,compose_mask

class ViewerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
    def test_channels_no_mutation(self):
        a=np.array([[[10,20,30]]],dtype=np.uint8)
        self.assertEqual(channel_view(a,"RB").tolist(),[[[10,0,30]]])
        self.assertEqual(a.tolist(),[[[10,20,30]]])
    def test_mask_opacity_and_regions(self):
        a=np.zeros((2,2,3),np.uint8)
        m=np.zeros_like(a);m[0,0,0]=255;m[1,1,1]=255
        self.assertTrue(np.array_equal(compose_mask(a,m,"nc",0),a))
        out=compose_mask(a,m,"nc",1)
        self.assertEqual(out[0,0].tolist(),[0,230,255])
        self.assertEqual(out[1,1].tolist(),[255,210,40])
        self.assertFalse(a.any())
        with self.assertRaises(ValueError):compose_mask(a,np.zeros((3,3),np.uint8),"ihc",.5)
    def test_camera_sync(self):
        x,y=ImagePane(),ImagePane()
        x.cameraChanged.connect(y.set_camera)
        x.set_image(np.zeros((100,100,3),np.uint8))
        y.set_image(np.zeros((100,100,3),np.uint8))
        x.change_camera(3,.3,.4)
        self.assertEqual((y.zoom,y.cx,y.cy),(3,.3,.4))
        x.fit()
        self.assertEqual((y.zoom,y.cx,y.cy),(1,.5,.5))

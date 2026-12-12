import unittest
import numpy as np
from external_correction import validate_rules,measure

class ExternalCorrectionTests(unittest.TestCase):
    def test_metrics_and_contract(self):
        r=dict(freeze_id="f",manifest=dict(schema=2,source_sha256="s",layers={"a":{"type":"binary"},"b":{"type":"instances"}},metrics={"area":"px2","n":"count","overlap":"%","mfi":"gray"}))
        rules=dict(schema=1,freeze_id="f",source_sha256="s",primary_layer="a",metrics={"area":dict(op="area_px2",layer="a"),"n":dict(op="instance_count",layer="b"),"overlap":dict(op="overlap_percent",layer="a",other="b"),"mfi":dict(op="mean_intensity",layer="a",channel=1)})
        validate_rules(rules,r)
        a=np.zeros((10,10),np.uint8);a[2:6,2:6]=255
        b=np.zeros((10,10),np.int32);b[2:4,2:6]=1;b[8,8]=2
        image=np.zeros((10,10,3),np.uint8);image[:,:,1]=80
        values,mask=measure(image,{"a":a,"b":b},rules)
        self.assertEqual(values,dict(area=16,n=2,overlap=50,mfi=80))
        b[b==2]=0;a[2:4,2:6]=0
        self.assertEqual(measure(image,{"a":a,"b":b},rules)[0],dict(area=8,n=1,overlap=0,mfi=80))
        with self.assertRaises(ValueError):validate_rules(dict(rules,freeze_id="wrong"),r)
        with self.assertRaises(ValueError):validate_rules(dict(rules,metrics={**rules["metrics"],"n":dict(op="eval",layer="b")}),r)

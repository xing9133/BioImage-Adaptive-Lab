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

    def test_instance_objects(self):
        from external_correction import measure_objects,same_objects
        image=np.zeros((10,10,3),np.uint8);image[:,:,1]=90
        z=np.zeros((10,10),np.int32);z[2:4,2:4]=1;z[6:8,6:8]=2
        a=np.zeros((10,10),np.uint8);a[2:4,2:3]=255
        record=dict(freeze_id="f",manifest=dict(schema=2,source_sha256="s",layers={"cells":{"type":"instances"},"a":{"type":"binary"}},metrics={"count":"count"}))
        rules=dict(schema=2,freeze_id="f",source_sha256="s",primary_layer="cells",metrics={"count":dict(op="instance_count",layer="cells")},objects=dict(layer="cells",columns={"area":dict(op="area_px2"),"x":dict(op="centroid_x"),"mfi":dict(op="mean_intensity",channel=1),"overlap":dict(op="overlap_percent",other="a")}))
        validate_rules(rules,record)
        rows=measure_objects(image,{"cells":z,"a":a},rules)
        self.assertEqual(rows,[dict(id=1,area=4,x=2.5,mfi=90,overlap=50),dict(id=2,area=4,x=6.5,mfi=90,overlap=0)])
        self.assertTrue(same_objects([{k:str(v) for k,v in r.items()} for r in reversed(rows)],rows))
        self.assertFalse(same_objects([dict(rows[0],area=99),rows[1]],rows))
        z[z==2]=0
        self.assertEqual(len(measure_objects(image,{"cells":z,"a":a},rules)),1)
        self.assertEqual(measure(image,{"cells":z,"a":a},rules)[0]["count"],1)

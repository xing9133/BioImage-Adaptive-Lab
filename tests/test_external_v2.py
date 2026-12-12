import unittest,base64,json
import numpy as np
from external_protocol import decode_v2
from extension_review import inspect_external
from registry import digest
import io,zipfile

class V2Tests(unittest.TestCase):
    def fixture(self):
        mask=np.array([[0,255],[0,255]],np.uint8);labels=np.array([[0,1],[0,2]],dtype="<i4")
        encode=lambda a:base64.b64encode(a.tobytes()).decode()
        m=dict(metrics={"count":"count"},layers={"marker":{"type":"binary","description":"marker"},"cells":{"type":"instances","description":"cells"}})
        data=dict(schema=2,summary={"count":2},objects=[],mask=encode(mask),layers=dict(marker=encode(mask),cells=encode(labels)))
        return m,data
    def test_valid_and_bad(self):
        m,d=self.fixture()
        s,rows,mask,layers=decode_v2(json.dumps(d).encode(),(2,2,3),m)
        self.assertEqual(s["count"],2);self.assertEqual(int(layers["cells"].max()),2)
        for bad in ({},dict(d["layers"],extra="AA=="),dict(d["layers"],cells="AA=="),dict(d["layers"],cells=base64.b64encode(np.full((2,2),-1,dtype="<i4").tobytes()).decode())):
            with self.assertRaises(ValueError):decode_v2(json.dumps(dict(d,layers=bad)).encode(),(2,2,3),m)
    def test_manifest(self):
        m,_=self.fixture();source=b"def analyze(image, params):\n    return {}\n"
        m.update(schema=2,algorithm_id="test_v2",name="test",version="1",input="rgb8_array_v1",dependencies=[],scope="test",source_sha256=digest(source))
        def pack():
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,"w") as z:
                z.writestr("manifest.json",json.dumps(m));z.writestr("algorithm.py",source);z.writestr("README.md","test")
            return buf.getvalue()
        self.assertEqual(inspect_external(pack())[0]["manifest"]["schema"],2)
        m["layers"]["../bad"]=m["layers"]["marker"]
        with self.assertRaises(ValueError):inspect_external(pack())

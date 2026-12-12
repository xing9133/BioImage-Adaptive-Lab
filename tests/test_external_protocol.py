import unittest,json,base64
import numpy as np
from external_protocol import request,decode_result
from external_runner import command

class ExternalProtocolTest(unittest.TestCase):
    def test_strict_output(self):
        mask=base64.b64encode(bytes([0,255,0,255])).decode()
        data={"schema":1,"summary":{"area":2},"objects":[{"x":1,"y":1}],"mask":mask}
        s,r,m=decode_result(json.dumps(data).encode(),(2,2,3),{"area":"px2"})
        self.assertEqual(s["area"],2);self.assertEqual(int((m>0).sum()),2)
        for bad in ({"summary":{"area":float("nan")}},{"summary":{"unknown":2}},{"mask":"AAAA"},{"objects":[{"x":"=cmd"}]}):
            with self.assertRaises(ValueError):decode_result(json.dumps(dict(data,**bad)).encode(),(2,2,3),{"area":"px2"})
    def test_request_and_flags(self):
        with self.assertRaises(ValueError):request(np.zeros((2,2,3),np.uint8),"",{"x":True})
        c=command(["--context","default"],"sha256:"+"a"*64,"test")
        for flag in ("--network","--read-only","--cap-drop","--memory","--pids-limit","--pull","--user"):self.assertIn(flag,c)
        for flag in ("--privileged","--mount","-v","--use-api-socket"):self.assertNotIn(flag,c)

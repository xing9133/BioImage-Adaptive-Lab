import tempfile,unittest,zipfile,json
from pathlib import Path
import numpy as np
from PIL import Image
from custom_request import validate_need,export_request,metric_coverage
from workspace_preview import rgb8

class RequestTests(unittest.TestCase):
    def test_lossless_sanitized_and_no_code(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"private-name.png";a=np.zeros((16,20,3),np.uint8);a[3:6,4:9,1]=124
            Image.fromarray(a).save(p)
            need=validate_need("lipid droplets","R=IBA1 G=BODIPY B=DAPI","per identified cell","droplet_count | count | count per ROI")
            dest=export_request(need,[p],root/"request.zip")
            with zipfile.ZipFile(dest) as z:
                self.assertEqual(set(z.namelist()),{"samples/field-01.png","request.json","CHATGPT_REQUEST.txt","files-sha256.json"})
                m=json.loads(z.read("request.json"));self.assertEqual(m["samples"][0]["shape"],[16,20,3])
                self.assertNotIn("private-name",str(m));self.assertNotIn(str(root),str(m))
                import io
                self.assertTrue(np.array_equal(np.asarray(Image.open(io.BytesIO(z.read("samples/field-01.png")))),a))
            with self.assertRaises(FileExistsError):export_request(need,[],dest)
    def test_metrics_validation_and_empty_sample(self):
        need=validate_need("a","b","c","area | px2 | mask area\ncount | count | objects")
        self.assertFalse(metric_coverage(need,{"area":"um2","count":"count"})["complete"])
        self.assertTrue(metric_coverage(need,{"area":"px2","count":"count"})["complete"])
        with self.assertRaises(ValueError):validate_need("a","b","c","bad")
        with tempfile.TemporaryDirectory() as t:
            p=export_request(need,[],Path(t)/"request.zip")
            with zipfile.ZipFile(p) as z:self.assertEqual(json.loads(z.read("request.json"))["samples"],[])

    def test_natural_language_contract_unconfirmed(self):
        from custom_request import PROMPT
        need=validate_need("组织脂滴","R=IBA1 G=BODIPY B=DAPI","核周ROI","",metric_intent="每个细胞脂滴数量与面积")
        self.assertFalse(need["metric_contract_confirmed"])
        self.assertEqual(need["metrics"],{})
        self.assertFalse(metric_coverage(need,{})["complete"])
        with tempfile.TemporaryDirectory() as t:
            p=export_request(need,[],Path(t)/"request.zip")
            with zipfile.ZipFile(p) as z:
                data=json.loads(z.read("request.json"))
                self.assertEqual(data["metric_intent"],"每个细胞脂滴数量与面积")
                self.assertIn("等待用户明确确认",z.read("CHATGPT_REQUEST.txt").decode())

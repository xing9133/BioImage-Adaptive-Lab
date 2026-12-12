import unittest,tempfile,json,base64,io
from pathlib import Path
from PIL import Image,PngImagePlugin
import numpy as np
from ai_service import DEFAULT,request_text,SessionBudget
from ai_vision import prepare,validate_snapshots

class VisionTests(unittest.TestCase):
    def test_explicit_snapshot_and_payload(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"private-sample.png";a=np.zeros((12,13,3),np.uint8);a[3,4]=[30,90,200]
            info=PngImagePlugin.PngInfo();info.add_text("private","metadata")
            Image.fromarray(a).save(p,pnginfo=info)
            images=prepare([p]);im=images[0]
            with Image.open(io.BytesIO(im.png)) as pic:
                self.assertTrue(np.array_equal(np.asarray(pic),a));self.assertNotIn("private",pic.info)
            captured=[]
            def transport(req,timeout):
                captured.append(json.loads(req.data))
                return b'{"choices":[{"message":{"content":"review"},"finish_reason":"stop"}],"usage":{"total_tokens":12}}'
            c=dict(DEFAULT,model="vision-fixture")
            b=SessionBudget();b.send(c,"fake-key","test",transport,images=images)
            parts=captured[-1]["messages"][1]["content"]
            self.assertEqual(parts[2]["type"],"image_url")
            self.assertEqual(base64.b64decode(parts[2]["image_url"]["url"].split(",")[1]),im.png)
            self.assertNotIn("private-sample",json.dumps(captured[-1]))
            request_text(c,"fake-key","text",transport)
            self.assertIsInstance(captured[-1]["messages"][1]["content"],str)
            with self.assertRaises(ValueError):request_text(dict(c,provider="deepseek",base_url="https://api.deepseek.com",token_field="max_tokens"),"fake-key","test",transport,images=images)
            with self.assertRaises(ValueError):prepare([p],expected_hashes=["a"*64])
            with self.assertRaises(ValueError):prepare([p]*4)

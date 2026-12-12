import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from registry import Registry
from matching import match_frozen

class MatchingTests(unittest.TestCase):
    def test_matching_requires_protocol_and_frozen_environment(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);r=Registry(root/"db");p=root/"field.png"
            Image.fromarray(np.zeros((850,850,3),np.uint8)).save(p)
            pid=r.capture("nc")
            with self.assertRaises(ValueError):match_frozen(r,"nc",[p])
            self.assertEqual(match_frozen(r,"nc",[p],True)["candidates"],[])
            evidence=root/"review.txt";evidence.write_text("Synthetic workflow only",encoding="utf-8")
            r.freeze(pid,evidence,"Synthetic workflow only");r.activate(pid)
            result=match_frozen(r,"nc",[p],True)
            self.assertEqual(result["candidates"][0]["id"],pid)
            self.assertFalse(result["accuracy_certified"])
            with self.assertRaises(ValueError):match_frozen(r,"migration",[p],True)
            with patch("matching.environment",return_value={"different":True}):
                result=match_frozen(r,"nc",[p],True)
                self.assertEqual(result["candidates"],[])
                self.assertEqual(len(result["rejected"]),1)
    def test_reject_gray_and_mixed_shape(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);r=Registry(root/"db")
            a=root/"a.png";b=root/"b.png";g=root/"gray.png"
            Image.fromarray(np.zeros((30,30,3),np.uint8)).save(a)
            Image.fromarray(np.zeros((40,40,3),np.uint8)).save(b)
            Image.fromarray(np.zeros((30,30),np.uint8)).save(g)
            with self.assertRaises(ValueError):match_frozen(r,"ihc",[a,b],True)
            with self.assertRaises(ValueError):match_frozen(r,"ihc",[g],True)

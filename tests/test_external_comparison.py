import unittest
from external_comparison import compatible
class ExternalComparisonTests(unittest.TestCase):
    def test_contract(self):
        a=dict(algorithm_id="x",version="1",source_sha256="a",metrics={"area":"px2"})
        b=dict(a,version="2",source_sha256="b")
        self.assertTrue(compatible(a,b))
        self.assertFalse(compatible(a,dict(b,metrics={"area":"um2"})))
        self.assertFalse(compatible(a,dict(b,algorithm_id="other")))
        self.assertFalse(compatible(a,dict(b,source_sha256="a")))

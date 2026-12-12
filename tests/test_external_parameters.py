import os,unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtWidgets import QApplication
from external_parameter_schema import validate_schema,values
from external_parameter_dialog import ExternalParameters

class ExternalParameterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_source_binding_and_form(self):
        m={"source_sha256":"a"*64}
        data=dict(schema=1,source_sha256="a"*64,fields={"threshold":dict(label="阈值",unit="gray",description="校准",type="integer",min=0,max=254,default=None)})
        fields=validate_schema(data,m)
        with self.assertRaises(ValueError):validate_schema(dict(data,source_sha256="b"*64),m)
        for x in ("","12.5","255","nan"):
            with self.assertRaises(ValueError):values(fields,{"threshold":x})
        d=ExternalParameters(fields);d.inputs["threshold"].setText("43");d.confirm()
        self.assertEqual(d.result_params,{"threshold":43})
        d.close()
        with self.assertRaises(ValueError):validate_schema(dict(data,fields={"threshold":dict(fields["threshold"],default=True)}),m)

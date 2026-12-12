import os,tempfile,unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
from PySide6.QtWidgets import QApplication
from custom_request_dialog import CustomRequestDialog
from registry import Registry

class CustomRequestGUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_plain_language_and_exact_modes(self):
        with tempfile.TemporaryDirectory() as t:
            d=CustomRequestDialog(Registry(Path(t)),[])
            d.experiment.setPlainText("组织脂滴");d.channels.setPlainText("R=IBA1 G=BODIPY B=DAPI")
            d.conditions.setPlainText("固定ROI");d.metrics.setPlainText("每细胞脂滴数")
            self.assertFalse(d.need()["metric_contract_confirmed"])
            d.search();self.assertIn("无法做精确",d.results.toPlainText())
            d.advanced_metrics.setChecked(True)
            d.metrics.setPlainText("droplet_count | count | ROI内数量")
            self.assertTrue(d.need()["metric_contract_confirmed"])
            d.search();self.assertIn("BODIPY",d.results.toPlainText());d.close()

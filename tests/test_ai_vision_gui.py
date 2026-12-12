import os,tempfile,unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QMessageBox
from PIL import Image
from registry import Registry
from ai_service import SessionBudget
from ai_service_dialog import AIServiceDialog
from ai_vision import prepare

class VisionGUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_preview_and_separate_consent(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"field.png";Image.new("RGB",(12,12),(12,90,50)).save(p)
            b=SessionBudget();d=AIServiceDialog(Registry(root/"db"),b,images=prepare([p]))
            try:
                self.assertFalse(d.image_consent.isChecked())
                self.assertFalse(d.consent.isChecked())
                self.assertFalse(d.image_preview.pixmap().isNull())
                d.model.setText("fixture");d.key.setText("fake-key");d.consent.setChecked(True)
                with patch.object(QMessageBox,"warning") as warn:d.send()
                warn.assert_called_once();self.assertEqual(b.attempts,0)
                d.image_consent.setChecked(True)
                with patch.object(QMessageBox,"question",return_value=QMessageBox.No):d.send()
                self.assertEqual(b.attempts,0)
            finally:d.close()

import os,tempfile,unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication
from app import Window
from registry import Registry

class MaintenanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_add_appends_and_skips_same_path(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"a.png";q=root/"b.png"
            Image.fromarray(np.zeros((16,16,3),np.uint8)).save(p)
            Image.fromarray(np.ones((16,16,3),np.uint8)).save(q)
            with patch("app.Registry",return_value=Registry(root/"db")):w=Window()
            try:
                with patch("app.QFileDialog.getOpenFileNames",return_value=([str(p)],"")):w.choose()
                self.assertEqual(w.paths,[p.resolve()])
                with patch("app.QFileDialog.getOpenFileNames",return_value=([str(p),str(q),str(q)],"")):w.choose()
                self.assertEqual(w.paths,[p.resolve(),q.resolve()]);self.assertEqual(w.list.count(),2)
                self.assertEqual(w.list.currentRow(),1);self.assertIsNone(w.root)
                with patch("app.QFileDialog.getOpenFileNames",return_value=([],"")):w.choose()
                self.assertEqual(w.list.count(),2)
                w.reset();self.assertEqual(w.list.count(),0);self.assertEqual(w.status.text(),"准备就绪")
            finally:w.close()
    def test_conflicting_locks_refused_before_state_change(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"project";p.mkdir()
            (p/"algorithm-lock.json").write_text("{}");(p/"specialist-lock.json").write_text("{}")
            with patch("app.Registry",return_value=Registry(root/"db")):w=Window()
            try:
                with patch("app.QFileDialog.getExistingDirectory",return_value=str(p)),patch("app.QMessageBox.warning") as msg:w.choose_project()
                msg.assert_called_once();self.assertIn("互斥",msg.call_args.args[2]);self.assertIsNone(w.project)
            finally:w.close()
    def test_missing_project_lock_cannot_launch(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"project";p.mkdir()
            with patch("app.Registry",return_value=Registry(root/"db")):w=Window()
            try:
                w.project=p;w.paths=[root/"missing.png"]
                with patch("app.QMessageBox.warning") as msg,patch("app.Worker") as worker:w.launch()
                msg.assert_called_once();worker.assert_not_called()
                w.busy(True);w.busy(False);self.assertFalse(w.start.isEnabled());self.assertFalse(w.one.isEnabled())
            finally:w.close()

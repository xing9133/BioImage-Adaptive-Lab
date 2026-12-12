"""Headless desktop integration smoke tests; not visual acceptance."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QMessageBox
from app import Window,LibraryDialog
from registry import Registry

class DesktopSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_library_and_project_switch(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); r=Registry(root/"library")
            pid=r.capture("nc")
            evidence=root/"qc.txt"; evidence.write_text("Synthetic UI test only",encoding="utf-8")
            r.freeze(pid,evidence,"Synthetic UI test only")
            r.activate(pid)
            with patch("app.Registry",return_value=r):
                w=Window()
            try:
                d=LibraryDialog(r,w)
                self.assertEqual(d.table.rowCount(),1)
                d.close()
                w.combo.setCurrentIndex(w.combo.findData("nc"))
                project=root/"experiment"; project.mkdir()
                with patch("app.QFileDialog.getExistingDirectory",return_value=str(project)), patch("app.QMessageBox.question",return_value=QMessageBox.Yes):
                    w.choose_project()
                self.assertEqual(w.project,project)
                self.assertFalse(w.combo.isEnabled())
                self.assertIn(pid[:12],w.project_status.text())
                w.leave_project()
                self.assertIsNone(w.project)
                self.assertTrue(w.combo.isEnabled())
            finally: w.close()

if __name__=="__main__":unittest.main()

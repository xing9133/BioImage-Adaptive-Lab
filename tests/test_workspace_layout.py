"""Actual Qt layout smoke tests; offscreen geometry, not human visual acceptance."""
import os,tempfile,unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication
from registry import Registry
from app import Window,STYLE

class WorkspaceLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_compact_layout_and_tool_states(self):
        with tempfile.TemporaryDirectory() as t:
            with patch("app.Registry",return_value=Registry(Path(t)/"db")):w=Window()
            w.setStyleSheet(STYLE)
            try:
                for width,height in ((850,620),(1280,800)):
                    w.resize(width,height);w.show();w.advanced_toggle.setChecked(True);self.app.processEvents()
                    self.assertLessEqual(w.width(),width+30)
                    for b in (w.lib,w.adaptive,w.match_button,w.external_compare_button,w.ai_service_button,w.ai_vision_button,w.codex_button,w.runtime_button,w.correct,w.review,w.export_results,w.validation_button,w.freeze_button):
                        self.assertTrue(b.isVisible(),b.text())
                        pos=b.mapTo(w,QPoint(0,0))
                        self.assertGreaterEqual(pos.x(),0);self.assertGreaterEqual(pos.y(),0)
                        self.assertLessEqual(pos.x()+b.width(),w.width())
                        self.assertLessEqual(pos.y()+b.height(),w.height())
                    self.assertGreaterEqual(w.views[0].width(),150);self.assertGreaterEqual(w.views[1].width(),150)
                    self.assertFalse(w.workspace_split.childrenCollapsible());self.assertFalse(w.result_split.childrenCollapsible())
                    w.busy(True)
                    for b in (w.lib,w.adaptive,w.ai_service_button,w.runtime_button,w.external_compare_button):self.assertFalse(b.isEnabled())
                    w.busy(False);self.assertTrue(w.lib.isEnabled())
                    w.advanced_toggle.setChecked(False);self.app.processEvents();self.assertFalse(w.advanced_panel.isVisible())
            finally:w.close()

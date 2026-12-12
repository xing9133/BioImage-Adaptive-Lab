import os,tempfile,unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from registry import Registry
from app import Window,Worker,EXTERNAL_KIND
from external_workspace import project_record,workspace_rows

class ExternalWorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_open_restart_leave_and_worker_dispatch(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);r=Registry(root/"db");project=root/"project";project.mkdir()
            fid="a"*64
            (project/"external-lock.json").write_text('{"schema":1,"freeze_id":"'+fid+'"}')
            record=dict(freeze_id=fid,manifest=dict(name="Custom assay",version="1",scope="Synthetic"),params={"threshold":30})
            with patch("app.Registry",return_value=r):w=Window()
            try:
                with patch("external_workspace.get_frozen",return_value=record):
                    w.enter_external_project(project)
                self.assertEqual(w.combo.currentData(),EXTERNAL_KIND)
                self.assertFalse(w.combo.isEnabled());self.assertFalse(w.category.isEnabled())
                self.assertTrue(w.external_button.isEnabled());self.assertIn("历史版本",w.external_button.text())
                self.assertIn("Docker",w.scope.text())
                with patch("external_freeze.run_frozen_external",return_value=(root,[dict(field=1,status="OK")])) as run:
                    worker=Worker(EXTERNAL_KIND,[root/"field.png"],project,project,r)
                    results=[];worker.done.connect(lambda p,rows:results.extend(rows));worker.run()
                    run.assert_called_once();self.assertEqual(results[0]["folder"],"001")
                w.leave_project()
                self.assertEqual(w.combo.count(),14);self.assertTrue(w.external_button.isEnabled())
                self.assertIsNone(w.external_frozen)
                (project/"algorithm-lock.json").touch()
                with self.assertRaises(ValueError):project_record(r,project)
            finally:w.close()
    def test_failed_external_rows_do_not_fabricate_remaining_views(self):
        rows=workspace_rows([dict(field=1,status="ERROR")])
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]["folder"],"001")

"""Regression of real threaded desktop operation; synthetic inputs only."""
import os,tempfile,unittest,json,time
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication
from app import Window
from registry import Registry
from specialist_local import verify_local
from specialist_selection import export_selected
from review_bundle import read_rows

class OperationMaintenanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_threaded_mixed_input_and_export(self):
        with tempfile.TemporaryDirectory(prefix="bioimage-") as t:
            root=Path(t)/"科研 空格";root.mkdir()
            a=root/"正常.png";bad=root/"损坏.png";gray=root/"灰度.png";b=root/"其他.png"
            x=np.zeros((64,64,3),np.uint8);x[8:16,8:16,1]=100
            Image.fromarray(x).save(a);bad.write_bytes(b"not a png")
            Image.fromarray(x[:,:,1]).save(gray)
            x[24:32,24:32,1]=100;Image.fromarray(x).save(b)
            with patch("app.Registry",return_value=Registry(root/"算法库")):w=Window()
            try:
                w.combo.setCurrentIndex(w.combo.findData("fluorescence_mfi"))
                w.specialist_params["fluorescence_mfi"]=dict(channel=1,threshold=50,background=0)
                with patch("app.QFileDialog.getOpenFileNames",return_value=([str(a),str(bad),str(gray),str(b)],"")):w.choose()
                w.list.setCurrentRow(1);self.assertIsNone(w.cached_original);self.assertIn("RGB8",w.status.text())
                w.list.setCurrentRow(0);self.assertIsNotNone(w.cached_original);self.assertNotIn("不能用于",w.status.text())
                with patch("app.QFileDialog.getExistingDirectory",return_value=str(root/"结果")):w.launch()
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    self.app.processEvents()
                    if w.worker and not w.worker.isRunning() and w.root and w.start.isEnabled():break
                    time.sleep(.01)
                self.app.processEvents()
                self.assertFalse(w.worker.isRunning());self.assertIsNotNone(w.root)
                self.assertEqual([r["status"] for r in w.rows],["OK","ERROR","ERROR","OK"])
                self.assertEqual(w.result_indices,[0,1,2,3])
                self.assertEqual(w.rows[0]["positive_area_px2"],64);self.assertEqual(w.rows[3]["positive_area_px2"],128)
                self.assertFalse(w.freeze_button.isEnabled());self.assertFalse(w.validation_button.isEnabled())
                m,rows=verify_local(w.root);self.assertEqual(m["status"],"PARTIAL")
                sources={r["folder"]:p for r,p in zip(rows,w.paths)}
                out=export_selected(w.root,sources,{r["folder"]:None for r in rows},root/"最终.csv")
                exported=read_rows(out)
                self.assertEqual([r["status"] for r in exported],["OK","ERROR","ERROR","OK"])
                self.assertEqual(exported[1]["result_source"],"ERROR")
                self.assertEqual(exported[1].get("positive_area_px2",""),"")
                w.select_result(3,0);self.assertEqual(w.list.currentRow(),3);self.assertIsNotNone(w.cached_result)
                w.select_result(1,0);self.assertIsNone(w.cached_result);self.assertFalse(w.correct.isEnabled())
                w.select_result(0,0);self.assertIsNotNone(w.cached_result);self.assertIn("2/4",w.status.text())
                saved=w.root
                w.combo.setCurrentIndex(w.combo.findData("bodipy_droplets"))
                self.assertIsNone(w.root);self.assertFalse(w.export_results.isEnabled())
                self.assertEqual(w.bar.value(),0);self.assertTrue(saved.is_dir())
            finally:
                if w.worker and w.worker.isRunning():w.worker.wait(30000)
                w.close()
    def test_same_kind_lock_replacement_refused(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);reg=Registry(root/"db");pid=reg.capture("nc")
            evidence=root/"review.txt";evidence.write_text("Synthetic maintenance fixture")
            reg.freeze(pid,evidence,"Synthetic test");reg.activate(pid)
            project=root/"project";reg.lock_project(project,"nc",pid)
            with patch("app.Registry",return_value=reg):w=Window()
            try:
                with patch("app.QFileDialog.getExistingDirectory",return_value=str(project)):w.choose_project()
                original=dict(w.seed_lock)
                changed=dict(original,created="changed-record")
                (project/"algorithm-lock.json").write_text(json.dumps(changed),encoding="utf-8")
                # A valid same-kind record changed since opening is still a different identity.
                self.assertEqual(reg.project_lock(project),changed)
                with patch("app.QMessageBox.warning") as warn,patch("app.Worker") as worker:w.launch()
                warn.assert_called_once();worker.assert_not_called()
                self.assertFalse(w.start.isEnabled());w.busy(False);self.assertFalse(w.start.isEnabled())
                self.assertEqual(w.seed_lock,original)
            finally:w.close()

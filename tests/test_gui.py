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
                self.assertFalse(w.combo.isEnabled());self.assertFalse(w.category.isEnabled())
                self.assertIn(pid[:12],w.project_status.text())
                w.leave_project()
                self.assertIsNone(w.project)
                self.assertTrue(w.combo.isEnabled())
            finally: w.close()


    def test_single_preview_maps_to_selected_image(self):
        import numpy as np
        from PIL import Image
        from engine import run_batch
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); r=Registry(root/"registry")
            with patch("app.Registry",return_value=r): w=Window()
            try:
                a=root/"a.png"; b=root/"b.png"
                Image.fromarray(np.zeros((850,850,3),np.uint8)).save(a)
                Image.fromarray(np.full((850,850,3),5,np.uint8)).save(b)
                w.combo.setCurrentIndex(w.combo.findData("nc"))
                w.paths=[a,b]; w.list.addItems([a.name,b.name]); w.list.setCurrentRow(1)
                out,rows=run_batch("nc",[b],root/"output")
                w.job_indices=[1]; w.job_kind="nc"; w.single_preview=True
                w.complete(out,rows)
                self.assertEqual(w.result_indices,[1])
                self.assertIsNotNone(w.cached_result)
                w.list.setCurrentRow(0)
                self.assertIsNone(w.cached_result)
                w.select_result(0,0)
                self.assertEqual(w.list.currentRow(),1)
                self.assertIsNotNone(w.cached_result)
                w.channel.setCurrentIndex(w.channel.findData("B"))
                self.assertEqual(w.rows[0]["n_nuclei"],0)
                self.assertEqual(w.cached_original[0,0].tolist(),[5,5,5])
                Image.fromarray(np.full((850,850,3),7,np.uint8)).save(b)
                w.preview(1)
                self.assertIsNone(w.cached_result)
                self.assertIn("原图已变更",w.status.text())
            finally:w.close()


    def test_specialist_main_window_preview_and_batch(self):
        import numpy as np
        from PIL import Image
        from specialist_local import run_local
        from specialist_packages import SPECS
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);r=Registry(root/"registry")
            with patch("app.Registry",return_value=r):w=Window()
            try:
                a=root/"a.png";b=root/"b.png"
                x=np.zeros((16,16,3),np.uint8);x[1:3,1:3,1]=100
                Image.fromarray(x).save(a)
                x[4:6,4:6,1]=100;Image.fromarray(x).save(b)
                self.assertGreaterEqual(w.combo.count(),len(SPECS)+4)
                w.combo.setCurrentIndex(w.combo.findData("fluorescence_mfi"))
                self.assertTrue(w.project_button.isEnabled())
                w.specialist_params["fluorescence_mfi"]=dict(channel=1,threshold=50,background=0)
                w.paths=[a,b];w.list.addItems([a.name,b.name]);w.list.setCurrentRow(1)
                out,rows=run_local("fluorescence_mfi",[b],root/"preview",w.specialist_params["fluorescence_mfi"])
                w.job_indices=[1];w.job_kind="fluorescence_mfi";w.single_preview=True;w.complete(out,rows);w.busy(False)
                self.assertEqual(w.rows[0]["positive_area_px2"],8)
                self.assertIsNotNone(w.cached_result)
                self.assertTrue(w.correct.isEnabled())
                self.assertTrue(w.review.isEnabled())
                self.assertTrue(w.export_results.isEnabled())
                w.list.setCurrentRow(0);self.assertIsNone(w.cached_result)
                out,rows=run_local("fluorescence_mfi",[a,b],root/"batch",w.specialist_params["fluorescence_mfi"])
                w.job_indices=[0,1];w.single_preview=False;w.complete(out,rows)
                self.assertEqual([r["positive_area_px2"] for r in w.rows],[4,8])
                w.combo.setCurrentIndex(w.combo.findData("nc"))
                self.assertIsNone(w.root);self.assertTrue(w.project_button.isEnabled())
            finally:w.close()


    def test_specialist_locked_project_restart(self):
        import numpy as np
        from PIL import Image
        from specialist_local import run_local
        from specialist_freeze import freeze_local,lock_local
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);r=Registry(root/"registry");p=root/"field.png"
            Image.fromarray(np.zeros((16,16,3),np.uint8)).save(p)
            out,_=run_local("fluorescence_mfi",[p],root/"cal",dict(channel=1,threshold=50,background=0),scale=dict(um_per_px=.5,evidence="Synthetic"))
            fid=freeze_local(r,out,"Synthetic test")
            project=root/"project";lock_local(r,fid,project)
            with patch("app.Registry",return_value=Registry(root/"registry")):w=Window()
            try:
                with patch("app.QFileDialog.getExistingDirectory",return_value=str(project)):w.choose_project()
                self.assertEqual(w.local_frozen["freeze_id"],fid)
                self.assertEqual(w.combo.currentData(),"fluorescence_mfi")
                self.assertFalse(w.param_button.isEnabled())
                self.assertFalse(w.scale_button.isEnabled())
                self.assertIn("0.5",w.scope.text())
                w.leave_project()
                self.assertIsNone(w.local_frozen)
                self.assertTrue(w.param_button.isEnabled())
            finally:w.close()

    def test_category_navigation_and_advanced_tools(self):
        from app import ALGORITHM_GROUPS,ALGORITHM_LABELS
        from specialist_packages import SPECS
        from algorithms.seed import CATALOG
        with tempfile.TemporaryDirectory() as t:
            with patch("app.Registry",return_value=Registry(Path(t)/"registry")):w=Window()
            try:
                self.assertEqual(set(ALGORITHM_LABELS),set(CATALOG)|set(SPECS))
                self.assertEqual(sum(map(len,ALGORITHM_GROUPS.values())),14)
                for name,ids in ALGORITHM_GROUPS.items():
                    w.category.setCurrentIndex(w.category.findData(name))
                    self.assertIn(w.combo.currentData(),ids)
                    visible={w.combo.itemData(i) for i in range(w.combo.count()) if not w.combo.view().isRowHidden(i)}
                    self.assertEqual(visible,set(ids))
                w.combo.setCurrentIndex(w.combo.findData("ihc_nuclear"))
                self.assertEqual(w.category.currentData(),"免疫组化")
                self.assertFalse(w.advanced_panel.isVisible())
                w.show();self.app.processEvents()
                w.advanced_toggle.setChecked(True);self.app.processEvents()
                self.assertTrue(w.advanced_panel.isVisible())
                w.busy(True);self.assertFalse(w.category.isEnabled());w.busy(False)
                self.assertTrue(w.category.isEnabled())
            finally:w.close()

if __name__=="__main__":unittest.main()

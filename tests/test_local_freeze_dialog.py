import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from local_freeze_dialog import inspect_records,LocalFreezeDialog
from registry import Registry,canonical,digest

class FreezeLibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_compatible_history_and_corrupt_record_visible(self):
        with tempfile.TemporaryDirectory() as t:
            r=Registry(Path(t));folder=r.root/"local-specialist-frozen";folder.mkdir()
            for version in ("old","new"):
                fields=dict(schema=1,identity=dict(algorithm="fluorescence_mfi",version=version),
                            parameters={"channel":1},physical_scale=None)
                fid=digest(canonical(fields))
                (folder/(fid+".json")).write_bytes(canonical(dict(fields,freeze_id=fid,note="synthetic")))
            (folder/("a"*64+".json")).write_text("bad",encoding="utf-8")
            with patch("local_freeze_dialog.execution_identity",return_value=dict(algorithm="fluorescence_mfi",version="new")):
                records=inspect_records(r)
                self.assertEqual(len(records),3);self.assertEqual(sum(x["compatible"] for x in records),1)
                self.assertEqual(sum(bool(x["error"]) for x in records),1)
                d=LocalFreezeDialog(r);self.assertEqual(d.table.rowCount(),3)
                d.status_filter.setCurrentIndex(d.status_filter.findData("compatible"))
                self.assertEqual(d.table.rowCount(),1);self.assertIn("synthetic",d.detail.toPlainText())
                d.status_filter.setCurrentIndex(d.status_filter.findData("other"))
                self.assertEqual(d.table.rowCount(),2);d.close()

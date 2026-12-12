"""Qt AI failure recovery tests, with no real credentials or network."""
import os,tempfile,time,unittest,threading
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QMessageBox
from ai_service_dialog import AIServiceDialog
from ai_service import SessionBudget
from registry import Registry
class AIMaintenanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def drain(self,d):
        deadline=time.monotonic()+10
        while d.worker is not None and time.monotonic()<deadline:
            self.app.processEvents();time.sleep(.005)
        self.assertIsNone(d.worker)
    def test_consent_and_thread_failure_recovery(self):
        with tempfile.TemporaryDirectory() as t:
            budget=SessionBudget();d=AIServiceDialog(Registry(Path(t)/"db"),budget,prompt="fixture",expected_metrics={"area":"px2"})
            release=threading.Event()
            def fail(*args,**kwargs):
                if not release.wait(5):raise RuntimeError("fixture wait expired")
                budget.attempts+=1;budget.unknown_usage+=1
                raise RuntimeError("network timeout fixture-secret")
            warning=patch("ai_service_dialog.QMessageBox.warning",side_effect=AssertionError("Unexpected AI dialog warning"));warning.start();self.addCleanup(warning.stop)
            try:
                d.model.setText("fixture");d.key.setText("fixture-secret");d.consent.setChecked(True)
                d.prompt.setPlainText("changed");self.assertFalse(d.consent.isChecked())
                d.consent.setChecked(True)
                with patch.object(budget,"send",side_effect=fail) as send,patch("ai_service_dialog.QMessageBox.question",return_value=QMessageBox.Yes):
                    d.send()
                    self.assertFalse(d.provider.isEnabled());self.assertFalse(d.prompt.isEnabled());self.assertFalse(d.send_button.isEnabled())
                    self.assertFalse(d.consent.isChecked());d.reject()
                    release.set();self.drain(d);self.assertEqual(send.call_count,1)
                self.assertTrue(d.send_button.isEnabled());self.assertTrue(d.provider.isEnabled())
                self.assertIn("timeout",d.output.toPlainText());self.assertNotIn("fixture-secret",d.output.toPlainText())
                self.assertFalse(d.package_button.isEnabled());self.assertIsNone(d.complete_text)
                result=dict(text="OK",finish_reason="stop",usage={})
                d.consent.setChecked(True)
                with patch.object(budget,"send",return_value=result) as send,patch("ai_service_dialog.QMessageBox.question",return_value=QMessageBox.Yes):
                    d.send(True);self.drain(d);self.assertEqual(send.call_count,1)
                    self.assertEqual(send.call_args.args[2],"Reply with the single word OK.")
                    self.assertEqual(send.call_args.kwargs["images"],())
                self.assertEqual(d.output.toPlainText(),"OK");self.assertIsNone(d.complete_text);self.assertFalse(d.package_button.isEnabled())
                d.consent.setChecked(True)
                with patch.object(budget,"send",return_value=dict(result,text="candidate",finish_reason="stop")),patch("ai_service_dialog.QMessageBox.question",return_value=QMessageBox.Yes):
                    d.send();self.drain(d)
                self.assertEqual(d.complete_text,"candidate");self.assertTrue(d.package_button.isEnabled())
            finally:
                release.set()
                if d.worker and d.worker.isRunning():d.worker.wait(10000)
                self.app.processEvents();d.reject()

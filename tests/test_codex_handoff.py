import os,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import Mock
from codex_handoff import login_status

class CodexStatusTests(unittest.TestCase):
    def test_fixed_argv_no_token_capture(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/("codex.exe" if os.name=="nt" else "codex");p.touch()
            run=Mock(return_value=subprocess.CompletedProcess([],0))
            self.assertEqual(login_status(p,run),"authenticated")
            self.assertEqual(run.call_args.args[0],[str(p),"login","status"])
            self.assertFalse(run.call_args.kwargs["shell"]);self.assertEqual(run.call_args.kwargs["stdout"],subprocess.DEVNULL)
            run.return_value=subprocess.CompletedProcess([],1)
            self.assertEqual(login_status(p,run),"not_confirmed")
            run.side_effect=subprocess.TimeoutExpired([],15)
            self.assertEqual(login_status(p,run),"unavailable")

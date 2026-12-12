import unittest,json,subprocess
from unittest.mock import patch
from runtime_readiness import inspect_environment

class ReadinessTests(unittest.TestCase):
    def test_missing_cli(self):
        with patch("runtime_readiness.shutil.which",return_value=None),patch("runtime_readiness.cli") as cli:
            r=inspect_environment(None);self.assertFalse(r["cli_available"]);cli.assert_not_called()
    def test_refuse_remote_before_info(self):
        with patch("runtime_readiness.shutil.which",return_value="docker"),patch("runtime_readiness.cli",side_effect=[b"remote",b'[{"Endpoints":{"docker":{"Host":"tcp://remote:2375"}}}]']) as cli:
            r=inspect_environment(None);self.assertFalse(r["local_linux"]);self.assertEqual(cli.call_count,2)
    def test_current_and_old_image(self):
        current="sha256:"+"a"*64;old="sha256:"+"b"*64
        def image(i):return json.dumps([{"Id":i,"Config":{}}]).encode()
        responses=[b"default",b'[{"Endpoints":{"docker":{"Host":"unix:///var/run/docker.sock"}}}]',b"linux",image(current),subprocess.CalledProcessError(1,["docker"]),image(old)]
        records=[dict(freeze_id="c"*64,runner_image_id=old,manifest=dict(name="custom",version="1"))]
        with patch("runtime_readiness.shutil.which",return_value="docker"),patch("runtime_readiness.cli",side_effect=responses) as cli,patch("runtime_readiness.list_frozen",return_value=records):
            r=inspect_environment(None)
            self.assertTrue(r["local_linux"]);self.assertEqual(r["runners"][0]["status"],"present")
            self.assertEqual(r["runners"][1]["status"],"missing_or_unavailable")
            self.assertEqual(r["frozen"][0]["status"],"present")
            self.assertEqual(cli.call_args.args[0][-1],old)
            self.assertFalse(any("run" in x.args[0] or "pull" in x.args[0] for x in cli.call_args_list))

import tempfile,unittest,json
from pathlib import Path
from ai_service import DEFAULT,validate_config,save_config,load_config,request_text,SessionBudget,AIError,NoRedirect

class AIServiceTests(unittest.TestCase):
    def config(self,**kwargs):return dict(DEFAULT,model="model-fixture",**kwargs)
    def test_configs_and_secret_free_storage(self):
        with tempfile.TemporaryDirectory() as t:
            c=self.config();save_config(t,c);self.assertEqual(load_config(t),c)
            with self.assertRaises(ValueError):save_config(t,dict(c,key="secret"))
            self.assertNotIn("secret",(Path(t)/"ai-service.json").read_text())
        for url in ("http://example.com","https://key@example.com","https://example.com?v=secret","https://example.com/chat/completions"):
            with self.assertRaises(ValueError):validate_config(dict(self.config(),provider="compatible",base_url=url))
        with self.assertRaises(ValueError):validate_config(dict(self.config(),base_url="https://other.com"))
    def test_requests_and_budget(self):
        captured=[]
        def transport(req,timeout):
            captured.append((req,timeout))
            return json.dumps(dict(choices=[dict(message=dict(content="OK"),finish_reason="stop")],usage=dict(total_tokens=7))).encode()
        c=self.config(max_requests=2);budget=SessionBudget()
        self.assertEqual(budget.send(c,"fixture-secret","hello",transport)["text"],"OK")
        req=captured[-1][0];payload=json.loads(req.data)
        self.assertEqual(req.full_url,"https://api.openai.com/v1/chat/completions")
        self.assertEqual(req.get_header("Authorization"),"Bearer fixture-secret")
        self.assertEqual(payload["max_completion_tokens"],4096);self.assertFalse(payload["store"])
        d=dict(c,provider="deepseek",base_url="https://api.deepseek.com",token_field="max_tokens")
        budget.send(d,"fixture-secret","test",transport)
        self.assertEqual(json.loads(captured[-1][0].data)["max_tokens"],4096)
        self.assertEqual(budget.usage["total_tokens"],14)
        with self.assertRaises(AIError):budget.send(c,"fixture-secret","hello",transport)
        self.assertEqual(len(captured),2)
    def test_fail_closed(self):
        c=self.config(max_requests=1);b=SessionBudget()
        with self.assertRaises(AIError):b.send(c,"secret","x",lambda *_:b'{"bad":1}')
        self.assertEqual(b.unknown_usage,1);self.assertEqual(b.attempts,1)
        with self.assertRaises(AIError):NoRedirect().redirect_request(None,None,302,None,None,"https://other.com")
        with self.assertRaises(AIError):request_text(c,"secret","x",lambda *_:b'{"choices":[{"finish_reason":"tool_calls","message":{"content":"x","tool_calls":[{}]}}]}')

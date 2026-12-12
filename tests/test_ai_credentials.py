import unittest,uuid
from ai_service import DEFAULT
from ai_credentials import target,available,key_bytes,remember,retrieve,forget

class CredentialTests(unittest.TestCase):
    def config(self):
        return dict(DEFAULT,model="fixture",key_env="BIOIMAGE_TEST_"+uuid.uuid4().hex.upper())
    def test_scope(self):
        c=self.config()
        self.assertEqual(target(c),target(dict(c,model="other")))
        self.assertNotEqual(target(c),target(dict(c,provider="compatible",base_url="https://example.com/v1")))
        self.assertNotEqual(target(c),target(dict(c,key_env="OTHER")))
        self.assertNotIn(c["key_env"],target(c))
        for k in ("","a b","a\nb","x"*2561):
            with self.assertRaises(ValueError):key_bytes(k)
    @unittest.skipUnless(available(),"Windows only")
    def test_native_roundtrip(self):
        c=self.config()
        try:
            try:remember(c,"bioimage-ci-nonsecret-fixture")
            except OSError as e:
                if getattr(e,"winerror",None)==1312:self.skipTest("No Windows logon session for Credential Manager")
                raise
            self.assertEqual(retrieve(c),"bioimage-ci-nonsecret-fixture")
            self.assertTrue(forget(c));self.assertIsNone(retrieve(c));self.assertFalse(forget(c))
        finally:
            try:forget(c)
            except OSError:pass
    @unittest.skipIf(available(),"Non-Windows only")
    def test_no_plaintext_fallback(self):
        with self.assertRaises(RuntimeError):remember(self.config(),"fixture")

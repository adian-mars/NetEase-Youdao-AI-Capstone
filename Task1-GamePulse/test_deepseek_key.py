import os,sys,tempfile,unittest
from unittest.mock import patch
import deepseek_key as keys
import workflow


class KeyTest(unittest.TestCase):
    @unittest.skipUnless(sys.platform=="win32","Windows DPAPI")
    def test_local(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,{"LOCALAPPDATA":temp},clear=True):
            fake="sk-EXAMPLE-LOCAL-ONLY-1234"
            keys.store_key(fake)
            self.assertNotIn(fake.encode(),keys.location().read_bytes())
            self.assertEqual(keys.read_key(),fake)
            self.assertEqual(workflow.provider()[0],"deepseek")
            with self.assertRaises(ValueError):
                keys.store_key("bad")
            self.assertEqual(keys.read_key(),fake)
            os.environ["DEEPSEEK_API_KEY"]="override"
            self.assertEqual(keys.read_key(),"override")

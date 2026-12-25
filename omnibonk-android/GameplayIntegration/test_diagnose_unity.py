from pathlib import Path
import json,tempfile,unittest
from diagnose_unity import diagnose

class Check(unittest.TestCase):
    def test_isolated_editor_only_and_restore_response(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);workspace=root/'private'
            path=workspace/'Assets/Scripts/Assembly-CSharp/OmniBonkAndroid';path.mkdir(parents=True)
            (workspace/'.openbonk-workspace.json').write_text(json.dumps({'schema':1,'kind':'openbonk-local-unity-workspace'}))
            (path/'Plugin.cs').write_text('#if (UNITY_ANDROID && !UNITY_EDITOR) || (UNITY_EDITOR && !OMNIBONK_COMPILE_DIAGNOSTICS)\n#error guard\n#endif')
            (path/'NativeRuntimeBootstrap.cs').write_text('#if !OMNIBONK_COMPILE_DIAGNOSTICS\n#endif')
            unity=root/'stub-unity';unity.write_text('#!/bin/sh\nexit 0\n');unity.chmod(0o700)
            rsp=workspace/'Assets/csc.rsp';rsp.write_bytes(b'-unsafe\n')
            log=root/'editor.log'
            self.assertEqual(diagnose(workspace,unity,log,check=True),0)
            self.assertEqual(rsp.read_bytes(),b'-unsafe\n')
            self.assertEqual(diagnose(workspace,unity,log),0)
            self.assertEqual(rsp.read_bytes(),b'-unsafe\n')
            self.assertIn('#error guard',(path/'Plugin.cs').read_text())
            rsp.unlink()
            self.assertEqual(diagnose(workspace,unity,log),0)
            self.assertFalse(rsp.exists())
if __name__=='__main__':unittest.main()

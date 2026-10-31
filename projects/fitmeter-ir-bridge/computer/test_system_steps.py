"""Compile and exercise the exact ARM step-source C with mocked read-only IPC."""
from pathlib import Path
import subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
class SystemSteps(unittest.TestCase):
 def test_source(self):
  with tempfile.TemporaryDirectory() as folder:
   binary=Path(folder)/'steps'
   subprocess.run(['cc','-O2','-Wall','-Wextra','-Wno-pointer-to-int-cast','-I'+str(ROOT/'computer/stubs'),'-I'+str(ROOT/'3ds/source'),str(ROOT/'tests/test_system_steps.c'),str(ROOT/'3ds/source/system_steps.c'),'-o',str(binary)],check=True,capture_output=True)
   subprocess.run([str(binary)],check=True,capture_output=True)

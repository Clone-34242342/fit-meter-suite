"""First-run file chooser recovery without a display or proprietary fixtures."""
import importlib.util,json,os,sys,tempfile,types,unittest
from pathlib import Path
from unittest.mock import Mock,patch
spec=importlib.util.spec_from_file_location('portable',Path(__file__).with_name('portable.py'));portable=importlib.util.module_from_spec(spec);spec.loader.exec_module(portable)
class FakeApp:
 def __init__(self,*args):pass
 def setApplicationName(self,*args):pass
class Wizard(unittest.TestCase):
 def run_case(self,stored_bad,selections):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);firmware=root/'Fit Meter (World).bin';firmware.write_bytes(b'F'*65536)
   rom=root/'Mario.z64';rom.write_bytes(b'M'*8388608)
   cfg=root/'config.json';cfg.write_text(json.dumps({'rom':str(rom),**({'firmware':str(rom)} if stored_bad else {})}))
   dialog=Mock();dialog.getOpenFileName.side_effect=[(str(firmware) if x=='firmware' else str(rom) if x=='rom' else '', '') for x in selections]
   box=Mock();qt=types.SimpleNamespace(QApplication=FakeApp,QFileDialog=dialog,QMessageBox=box)
   with patch.dict(sys.modules,{'PyQt5.QtWidgets':qt}),patch.dict(os.environ,{'FITMETER_FIRMWARE':'','SM64_ROM':''}),patch.object(sys,'argv',['portable','mario']),patch.object(portable,'CONFIG',cfg),patch.object(portable,'PROJECTS',Path(__file__).resolve().parents[1]/'projects'),patch.object(portable.hashlib,'sha256',return_value=types.SimpleNamespace(hexdigest=lambda:'8d8f0301acec2d6fdd254f5bb23d8830e70710709cb8217e6f075388c0e897b6')),patch.object(portable.hashlib,'md5',return_value=types.SimpleNamespace(hexdigest=lambda:'20b854b239203baf6c961b850a4a51a2')),patch.object(portable.os,'execv') as execute:
    exitcode=None
    try:portable.main()
    except SystemExit as e:exitcode=e.code
    result=json.loads(cfg.read_text())
    if selections[-1]=='cancel':
     self.assertEqual(exitcode,0);self.assertNotIn('firmware',result);execute.assert_not_called()
    else:
     self.assertEqual(result['firmware'],str(firmware));execute.assert_called_once()
    self.assertEqual(dialog.getOpenFileName.call_count,len(selections))
    self.assertIn('64 KiB',dialog.getOpenFileName.call_args_list[0].args[1])
    self.assertEqual(box.warning.call_count,int(stored_bad)+selections.count('rom'))
 def test_stored_mario_rom_in_firmware_slot_reopens_picker(self):self.run_case(True,['firmware'])
 def test_cancel_clears_bad_persisted_firmware(self):self.run_case(True,['cancel'])
 def test_bad_new_selection_is_not_saved_and_can_retry(self):self.run_case(False,['rom','firmware'])
if __name__=='__main__':unittest.main()

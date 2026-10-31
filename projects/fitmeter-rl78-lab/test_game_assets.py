#!/usr/bin/env python3
"""Real game data + real firmware catches ACKed-but-corrupt short block writes."""
import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from game_assets import ROOT,DEFAULT_GAME,archive,extract,verify_assets
from replay import DEFAULT_FIRMWARE
from peripherals import LCD
class Tests(unittest.TestCase):
    def test_game_archive_and_complete_banks(self):
        with tempfile.TemporaryDirectory() as td:
            assets=extract(output=Path(td));self.assertEqual(len(assets['banks']),61)
            bad=Path(td)/'bad.jarc';bad.write_bytes(b'jCMP'+bytes(16))
            with self.assertRaises(Exception):archive(bad)
    def test_native_asset_setup_and_255_byte_corruption_regression(self):
        with tempfile.TemporaryDirectory(prefix='fitmeter-asset-test-') as td:
            td=Path(td);blank=td/'blank.bin';blank.write_bytes(bytes([255])*65536)
            def setup(label,extra=()):
                image=td/(label+'.bin');out=td/label
                subprocess.run([sys.executable,str(ROOT/'bridge_replay.py'),'--mode','setup','--eeprom-in',str(blank),'--eeprom-out',str(image),'--output',str(out),*extra],capture_output=True,text=True,check=True,timeout=30)
                report=json.loads((out/'report.json').read_text());self.assertTrue(report['passed']);self.assertEqual(len(report['operations']),64);return image
            good=setup('good');verification=verify_assets(good)
            self.assertTrue(verification['passed']);self.assertEqual(len(verification['checks']),11)
            p=subprocess.run([str(ROOT/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(good),'--max-steps','10000000'],input='tick 100\nkey center down\ntick 1200\nkey center up\ntick 200\nquit\n',capture_output=True,text=True,check=True)
            lcd=LCD()
            for e in map(json.loads,p.stdout.splitlines()):
                if e.get('event')=='lcd_bus':lcd.transfer(e['data'],bytes.fromhex(e['hex']))
            rendered_mii=b''.join(lcd.ram[page*256:page*256+80] for page in range(5))
            portraits=[bytes.fromhex(b['hex']) for b in extract()['banks'] if b['command']==0x83]
            self.assertIn(rendered_mii,portraits)
            source=ROOT.parent/'fitmeter-ir-bridge/3ds/source/protocol.c'
            if not source.exists():source=ROOT/'fixtures/protocol.c'
            badsource=td/'protocol.c';badsource.write_text(source.read_text().replace('if(n>509) n=509;','if(n>255) n=255;').replace('p[510]','p[256]'))
            (td/'protocol.h').write_bytes(source.with_suffix('.h').read_bytes())
            bad=setup('old-255-byte-writer',['--protocol-source',str(badsource)])
            self.assertFalse(verify_assets(bad)['passed'],'Old writer ACKs are insufficient: native readback must catch corruption')
            report={'passed':True,'game_banks_uploaded':61,'exact_native_record_checks':11,'native_lcd_mii_matches_game_portrait':True,'old_255_byte_writer_rejected_despite_acks':True,'personal_mii':False,'physical_ir_used':False}
            (ROOT/'results/game-assets-report.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':unittest.main()

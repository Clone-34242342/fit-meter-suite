#!/usr/bin/env python3
"""Execute the captured ARM send worker with modeled UART/kernel boundaries.
Requires unicorn in the project's work/venv. Does not access hardware or patch
any installed service. Virtual times are model inputs, not console measurements.
"""
import argparse,hashlib,json,struct
from pathlib import Path
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_LR,UC_ARM_REG_PC,UC_ARM_REG_SP
ROOT=Path(__file__).resolve().parent
DUMP=ROOT.parent/'fitmeter-ir-bridge/diagnostics/ir-sysmodule'

def run(size=7,policy="original"):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM);cpu.mem_map(0x100000,0x20000);cpu.mem_map(0x200000,0x10000)
    code=(DUMP/'code.bin').read_bytes();cpu.mem_write(0x100000,code);cpu.mem_write(0x111000,(DUMP/'data.bin').read_bytes())
    def word(addr,value):cpu.mem_write(addr,struct.pack('<I',value))
    word(0x113290,0x114000);word(0x1132ac,0x200000);word(0x1132b0,size)
    cpu.reg_write(UC_ARM_REG_SP,0x20f000);cpu.reg_write(UC_ARM_REG_LR,0x11f000)
    state={'now_ns':0,'last_stop_ns':0,'fifo_empty_ns':0,'sleeps_ns':[],'written':0,'unexpected_calls':[]}
    char_ns=10*1000000000/115200
    def ret(value=0):cpu.reg_write(UC_ARM_REG_R0,value);cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    def hook(uc,pc,n,unused):
        if pc==0x11f000:uc.emu_stop();return
        if pc==0x1071e0:
            count=uc.reg_read(UC_ARM_REG_R2);state['written']+=count
            state['fifo_empty_ns']=state['now_ns']+max(0,count-1)*char_ns
            state['last_stop_ns']=state['now_ns']+count*char_ns
            ret();return
        if pc==0x1076ec:
            # THR-empty interrupt when the last byte enters the shift register.
            state['now_ns']=max(state['now_ns'],state['fifo_empty_ns'])
            word(uc.reg_read(UC_ARM_REG_R0),0);ret();return
        if pc==0x107194:ret(64 if state['now_ns']>=state['fifo_empty_ns'] else 0);return
        if pc==0x1076a0:ret(0);return
        if pc==0x102fdc:
            ns=uc.reg_read(UC_ARM_REG_R0)|(uc.reg_read(UC_ARM_REG_R1)<<32)
            if policy=='temt-poll':
                # Candidate transport boundary: poll the shift-register-empty
                # flag, not just TX FIFO free space. I2C time is not modeled.
                while state['now_ns']<state['last_stop_ns']:
                    state['sleeps_ns'].append(50000);state['now_ns']+=50000
            elif policy=='short-sleep':state['sleeps_ns'].append(50000);state['now_ns']+=50000
            else:state['sleeps_ns'].append(ns);state['now_ns']+=ns
            ret();return
        if pc==0x109b80:raise RuntimeError('Captured worker entered its error path')
    cpu.hook_add(UC_HOOK_CODE,hook)
    cpu.emu_start(0x10bb5c,0x11f000,count=100000)
    if cpu.reg_read(UC_ARM_REG_PC)!=0x11f000:raise RuntimeError('Worker did not return within instruction bound')
    return {'policy':policy,'entry':'10BB5C','code_sha256':hashlib.sha256(code).hexdigest(),'bytes_written':state['written'],'worker_return_ns':state['now_ns'],'last_stop_ns':state['last_stop_ns'],'after_last_stop_ns':state['now_ns']-state['last_stop_ns'],'sleeps_ns':state['sleeps_ns'],'return_result':cpu.reg_read(UC_ARM_REG_R0),'hardware_boundaries_modeled':True,'not_included':['IPC scheduling','I2C transfer latency','worker cleanup','receiver setup','optical transceiver settling']}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=ROOT/'results/iru-send-worker.json');a=p.parse_args()
    report={'runs':[run(n,policy) for n in (5,7,8,16,64) for policy in ('original','short-sleep','temt-poll')],'physical_measurement':False,'candidate_boundary_hook_not_installed_patch':True}
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
if __name__=='__main__':main()

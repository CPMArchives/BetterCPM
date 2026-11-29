#!/usr/bin/env python3
"""Run a qualified IMSAI media set with the serial-only simulator."""
import argparse,os,subprocess
from pathlib import Path

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--media',type=Path,required=True);p.add_argument('--simulator',type=Path,required=True);p.add_argument('--roms',type=Path);a=p.parse_args()
 media=a.media.resolve();sim=a.simulator.resolve();roms=a.roms.resolve() if a.roms else sim.parent/'roms'
 for f in [sim,media/'system.conf',media/'disks/disk.map',roms/'mpu-a-rom.hex']:
  if not f.is_file():p.error('missing input: '+str(f))
 env={k:v for k,v in os.environ.items() if not k.startswith(('SIO1.','SIO2.','MODEM.'))};env.update({'SIO1.portA.device':'STDIO','SIO1.portB.device':'','SIO2.portA.device':'','SIO2.portB.device':''})
 result=subprocess.run([str(sim),'-z','-R','-M1','-f0','-c',str(media/'system.conf'),'-r',str(roms),'-d',str(media/'disks')],cwd=media,env=env)
 raise SystemExit(result.returncode)
if __name__=='__main__':main()

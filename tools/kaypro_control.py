"""Headless VirtualKaypro control with an isolated, checked WD1793 DRQ-status fix."""
import base64
import hashlib
import json
import os
from pathlib import Path
from platform_release import KAYPRO_BANNER
import queue
import re
import subprocess
import threading
import tarfile
import time

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def compile_harness(jar, output, *, fix_write_drq=True):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT/'tools/kaypro/KayproHarness.java'
    if fix_write_drq:
        archive=Path(jar).parent/'vkaypro.tgz'
        with tarfile.open(archive,'r:gz') as bundle:
            wd_original=bundle.extractfile('kaypro84/WD1793.java').read()
        if hashlib.sha256(wd_original).hexdigest()!='acbf068a77f638c6893348d25240114d4b3d0b74d98aadd95a081ffa0a4958c6':
            raise ValueError('Unsupported WD1793 source revision')
        wd_source=wd_original.decode('utf-8')
        old_raise='protected void raiseDrq() {\n\t\tdrqRaised_m = true;'
        old_lower='protected void lowerDrq() {\n\t\tdrqRaised_m = false;'
        if wd_source.count(old_raise)!=1 or wd_source.count(old_lower)!=1:
            raise ValueError('Unsupported WD1793 source: DRQ patch sites differ')
        wd_source=wd_source.replace(old_raise,old_raise+'\n\t\tstatusReg_m |= stat_DataRequest_c;')
        wd_source=wd_source.replace(old_lower,old_lower+'\n\t\tstatusReg_m &= ~stat_DataRequest_c;')
        wd_path=output/'WD1793.java'
        wd_path.write_text(wd_source)
        subprocess.run(['javac','-cp',str(jar),'-d',str(output),str(wd_path)],check=True)
    regression=ROOT/'tools/kaypro/FdcDrqCheck.java'
    subprocess.run(['javac','-cp',str(jar),'-d',str(output),str(source),str(regression)],check=True)
    checks={}
    if fix_write_drq:
        for label,entries in [('original',(jar,output)),('corrected',(output,jar))]:
            result=subprocess.run(['java','-cp',os.pathsep.join(map(str,entries)),'FdcDrqCheck'],
                                  check=True,capture_output=True,text=True)
            checks[label]=json.loads(result.stdout)
        if checks['original']!={'signal_raised':True,'raised_status':0,'consumed_status':0}:
            raise ValueError('Installed JAR does not reproduce the pinned DRQ defect')
        if checks['corrected']!={'signal_raised':True,'raised_status':2,'consumed_status':0}:
            raise ValueError('Corrected controller failed its DRQ regression')
    return {'jar_sha256':sha(jar), 'harness_sha256':sha(source),
            'write_drq_status_fix':fix_write_drq,'drq_status_regression':checks,
            'wd1793_original_sha256':hashlib.sha256(wd_original).hexdigest() if fix_write_drq else None,
            'wd1793_source_sha256':sha(wd_path) if fix_write_drq else None,
            'java_version':subprocess.run(['java','-version'],capture_output=True,text=True,check=True).stderr}


class KayproSession:
    def __init__(self, jar, classes, config, output):
        self.output = Path(output)
        self.replies = queue.Queue()
        self.lines = []
        self.errors = (self.output/'emulator.log').open('w')
        self.command = ['java','-Djava.awt.headless=true','-cp',os.pathsep.join((str(classes),str(jar))),
                        'KayproHarness',str(config)]
        self.process = subprocess.Popen(self.command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                        stderr=self.errors,text=True,bufsize=1,cwd=self.output)
        def reader():
            for line in self.process.stdout:
                self.lines.append(line)
                if line.startswith('@KAYPRO\t'):
                    _, kind, value = line.rstrip('\n').split('\t',2)
                    self.replies.put((kind,base64.b64decode(value).decode('utf-8')))
            self.replies.put(('ERROR','Emulator exited'))
        self.thread = threading.Thread(target=reader,daemon=True)
        self.thread.start()
        try:
            kind, value = self.replies.get(timeout=15)
            if kind != 'READY':
                raise RuntimeError(f'Emulator failed to start: {kind}: {value}')
        except Exception:
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait()
            self.thread.join(timeout=2)
            self.errors.close()
            (self.output/'control-transcript.txt').write_text(''.join(self.lines))
            raise

    def request(self, command, expected):
        self.process.stdin.write(command+'\n')
        self.process.stdin.flush()
        kind, value = self.replies.get(timeout=10)
        if kind != expected:
            raise RuntimeError(f'{command}: {kind}: {value}')
        return value

    def screen(self):
        return self.request('SCREEN','SCREEN')

    def video(self):
        return bytes.fromhex(self.request("VIDEO","VIDEO"))

    def paste(self, value):
        return self.request('PASTE\t'+base64.b64encode(value.encode()).decode(),'OK')

    def memory(self, address, count):
        return bytes.fromhex(self.request(f'READ\t{address:x}\t{count}','READ'))

    def wait_screen(self, marker, timeout=30):
        deadline = time.monotonic()+timeout
        banner = KAYPRO_BANNER
        while time.monotonic()<deadline:
            screen = self.screen()
            if marker == 'A0>':
                lines=screen.rstrip().splitlines()
                prompt=bool(lines and re.fullmatch(r'A0> *[_ ]*',lines[-1].strip()))
                if banner in screen and prompt:
                    return screen
            elif marker in screen:
                return screen
            time.sleep(.1)
        raise RuntimeError(f'Timed out waiting for {marker!r}:\n{screen}\n'+self.request('DEBUG','DEBUG'))

    def close(self):
        try:
            if self.process.poll() is None:
                self.request('QUIT','OK')
            self.process.wait(timeout=5)
        finally:
            if self.process.poll() is None:
                self.process.kill()
                self.process.wait()
            self.thread.join(timeout=2)
            self.errors.close()
            (self.output/'control-transcript.txt').write_text(''.join(self.lines))

    def __enter__(self): return self
    def __exit__(self,*args): self.close()

#!/usr/bin/env python3
"""Identify the supplied sector-image backend's unsupported WRITE TRACK path."""
import argparse,hashlib,json,subprocess,tarfile,zipfile
from pathlib import Path
from kaypro_control import sha


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--emulator-home',type=Path,default=Path.home()/'CPM/VirtualKaypro')
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    jar=a.emulator_home/'VirtualKaypro.jar'
    with tarfile.open(a.emulator_home/'vkaypro.tgz','r:gz') as bundle:
        source=bundle.extractfile('kaypro84/SectorFloppyImage.java').read()
    source_hash=hashlib.sha256(source).hexdigest()
    if source_hash!='e2ce2b6523ce6c67f5aef937a40ecd3cd3b34f4a1569a93a9e2c4b8a0d8effec':
        raise ValueError('Reassess WRITE TRACK support for this backend revision')
    path=out/'SectorFloppyImage.java';path.write_bytes(source)
    subprocess.run(['javac','-cp',str(jar),'-d',str(out),str(path)],check=True)
    with zipfile.ZipFile(jar) as archive:installed=archive.read('SectorFloppyImage.class')
    rebuilt=(out/'SectorFloppyImage.class').read_bytes()
    if installed!=rebuilt:raise AssertionError('Source does not identify the installed class')
    result={'status':'CONFIRMED LIMITATION','jar_sha256':sha(jar),'source_sha256':source_hash,
            'installed_class_sha256':hashlib.sha256(installed).hexdigest(),
            'rebuilt_class_sha256':hashlib.sha256(rebuilt).hexdigest(),
            'unmodified_source_matches_installed_class':True,
            'behavior':'writeData accepts track-stream bytes but does not decode or write them to the sector image',
            'consequence':'Physical formatting cannot be accepted on this backend. DUP exposes logical INIT only; FORMAT remains refused.'}
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print('CONFIRMED: installed sector-image backend discards WRITE TRACK data')


if __name__=='__main__':main()

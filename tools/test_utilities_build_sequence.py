"""Ensure the public --build path prepares companion binaries before packaging."""
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
import build_utilities_disk as disk

class BuildSequence(unittest.TestCase):
    def test_companion_builds_precede_packaging(self):
        called=[]
        def run(command,**kwargs):
            called.append(Path(command[1]).stem)
            if called[-1] == 'build_batch':
                self.assertEqual(command[2:], ['--assembler', str(Path.home() / 'bin/z80asm')])
            self.assertTrue(kwargs['check'])
        def package(*args, model2_system, posix_cpmtools):
            self.assertFalse(posix_cpmtools)
            self.assertIsNone(model2_system)
            self.assertIn('build_patch',called)
            self.assertIn('build_compare',called)
            self.assertIn('build_noah',called)
        with patch.object(sys,'argv',['build_utilities_disk.py','--build']),patch.object(disk.subprocess,'run',side_effect=run),patch.object(disk,'build',side_effect=package) as build:
            disk.main()
        build.assert_called_once()

    def test_model2_build_uses_the_supplied_system(self):
        system = Path('qualified-model2')
        with patch.object(sys, 'argv', ['build_utilities_disk.py', '--model2-system', str(system)]), \
             patch.object(disk.subprocess, 'run') as run, patch.object(disk, 'build') as build:
            disk.main()
        self.assertIn('build_batch.py', [Path(call.args[0][1]).name for call in run.call_args_list])
        build.assert_called_once()
        self.assertEqual(build.call_args.kwargs['model2_system'], system)
        self.assertEqual(build.call_args.args[0].name, 'model2-utilities-disks')

    def test_posix_driver_requires_explicit_selection(self):
        with patch.object(sys, 'argv', ['build_utilities_disk.py', '--posix-cpmtools']), \
             patch.object(disk, 'build') as build:
            disk.main()
        self.assertTrue(build.call_args.kwargs['posix_cpmtools'])

    def test_failed_builder_stops_packaging(self):
        import subprocess
        with patch.object(sys,'argv',['build_utilities_disk.py','--build']),patch.object(disk.subprocess,'run',side_effect=subprocess.CalledProcessError(1,'builder')),patch.object(disk,'build') as build:
            with self.assertRaises(subprocess.CalledProcessError):disk.main()
        build.assert_not_called()

if __name__=='__main__':unittest.main()

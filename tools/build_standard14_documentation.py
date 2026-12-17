#!/usr/bin/env python3
"""Build a review-only Standard 1.4 documentation ZIP from a committed revision."""
import argparse
import json
from pathlib import Path

from package_release_candidates import (ROOT, documentation_members, documentation_sources,
                                        encoded, git, sha, write_package)
from release_documentation import MANUALS
from release_source import forbidden_digests, verify_members

NAME = 'BetterCPM-1.4-Documentation-candidate'
NOTES = 'Supporting-Reference/releases/RELEASE-NOTES-1.4.md'
PLATFORMS = 'Supporting-Reference/releases/evidence/1.4-phase6/platforms.json'


def build(output, revision='HEAD'):
    commit = git('rev-parse', '--verify', '--end-of-options', revision+'^{commit}').decode().strip()
    tracked = documentation_sources(commit, '1.4')
    package = json.loads(tracked['metadata/release-package.json'])
    if package['version'] != '1.4' or package['status'] not in (
            'Standard 1.4 release candidate', 'qualified 1.4 release'):
        raise ValueError('expected Standard 1.4 candidate metadata')
    files, evidence = documentation_members(tracked, commit, '1.4')
    for name in MANUALS:
        if not files[name].startswith(b'# BetterCP/M (Standard) 1.4 '):
            raise ValueError('wrong manual edition in '+name)
    if NOTES not in files or NOTES.encode() not in files['README.md']:
        raise ValueError('missing local 1.4 release notes')
    media = json.loads(files[PLATFORMS])
    evidence['media_source'] = media['source']
    evidence['desktop_pending_at_recording'] = media['pending']
    notices = json.loads(tracked['packaging/1.4/third-party-notices.json'])
    statements = [n['work']+'\n'+n['notice'] for n in notices if 'documentation' in n['packages']]
    if not statements:
        raise ValueError('missing documentation notices')
    files['THIRD-PARTY-NOTICES.txt'] = ('\n\n'.join(statements)+'\n').encode()
    files['Provenance/MANIFEST.json'] = encoded({n: sha(b) for n,b in tracked.items()})
    verify_members(files, forbidden_digests(ROOT))
    record = dict(schema=1, package='documentation', version='1.4',
                  status='CANDIDATE; NOT ACCEPTED', source_commit=commit,
                  accepted_commit=None, tag=None, evidence=evidence,
                  files={n: sha(b) for n,b in files.items()})
    output.mkdir(parents=True, exist_ok=True)
    result = write_package(output/(NAME+'.zip'), NAME, files, record)
    return {**result, **evidence}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', default='HEAD')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.revision), indent=2))

"""Validate the family decision workflow. Standard also builds the shared register."""
import argparse
from collections import Counter
from html import escape
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'docs/engineering/decisions'
CENTRAL = (BASE / 'page.template.html').exists()
INDEX = BASE / 'register.json'
PAGE = ROOT / 'website/decisions.html'
PENDING = 'docs/engineering/decisions/pending/'
ACCEPTED = 'docs/engineering/decisions/accepted/'
REF = r'EDR-[0-9]{4,}'
STATES = {
    'History': ('Recorded', 'Proposed', 'Accepted', 'Rejected', 'Deferred', 'Planned', 'Experimental', 'Superseded'),
    'Implementation': ('Not established', 'Unimplemented', 'In progress', 'Partial', 'Implemented', 'Reported implemented', 'Experimental', 'Removed', 'Not applicable'),
    'Assessment': ('Unassessed', 'Under review', 'Supported', 'Questioned', 'Reconsideration recommended'),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse(path, candidate=False):
    require(not path.is_symlink() and path.is_file(), f'Expected regular file {path}')
    text = path.read_text(encoding='utf-8').strip()
    require(text, f'Empty record {path}')
    head, *parts = re.split(r'^## ', text, flags=re.M)
    title, *lines = head.strip().splitlines()
    prefix = '# ' if candidate else '# ' + path.stem + ' — '
    require(title.startswith(prefix) and title[len(prefix):].strip(), f'{path}: check title and ID')
    name = path.stem
    if candidate:
        require(re.fullmatch(r'[a-z0-9][a-z0-9-]+', name) and not re.match(r'edr-\d', name),
                f'{path}: use a descriptive lowercase slug without a permanent number')
    else:
        require(re.fullmatch(REF, name) and name == f'EDR-{int(name[4:]):04d}', f'Invalid ID {name}')
    meta = {}
    for line in filter(str.strip, lines):
        k, sep, v = line.partition(': ')
        require(sep and k not in meta and v.strip(), f'{path}: malformed or repeated field {k}')
        meta[k] = v.strip()
    for k in ('Subject', 'Category', 'Record', *STATES):
        require(k in meta and (k not in STATES or meta[k] in STATES[k]), f'{path}: check {k}')
    sections = {}
    for part in parts:
        key, _, body = part.partition('\n')
        require(key.strip() and key not in sections and body.strip(), f'{path}: empty or repeated {key}')
        sections[key] = body.strip()
    fields = ['Decision']
    if candidate or int(name[4:]) > 860:
        fields += ['Context', 'Alternatives', 'Reason', 'Consequences', 'Evidence']
        require('TODO' not in text, f'{path}: complete the template')
    for k in fields:
        require(k in sections, f'{path}: missing {k}')
    require(not re.search(r'\bEDR-(?!\d{4,}\b)', text), f'{path}: malformed reference')
    if meta['Assessment'] != 'Unassessed':
        require('Assessment evidence' in sections, f'{path}: include Assessment evidence')
    refs = set(re.findall(r'\b'+REF+r'\b', text)) - {name}
    return dict(id=name, title=title[len(prefix):], meta=meta, sections=sections, refs=sorted(refs))


def read_all(directory, candidate=False):
    entries = []
    for path in sorted(directory.iterdir()):
        if path.name == '.gitkeep':
            continue
        require(path.suffix == '.md', f'Unexpected file {path}')
        entries.append(parse(path, candidate))
    return entries


def validate(records, pending, known=None):
    ids = [r['id'] for r in records]
    require(len(set(ids)) == len(ids), 'Repeated permanent ID')
    if known is None:
        known = set(ids)
        require(known == {f'EDR-{n:04d}' for n in range(1,len(ids)+1)}, 'Missing permanent ID')
    for r in records + pending:
        missing = set(r['refs']) - known
        require(not missing, f"{r['id']}: unknown references {sorted(missing)}")


def inline(text):
    safe = escape(text, quote=False)
    safe = re.sub(r'\[([^\]\n]+)\]\((https://github\.com/[A-Za-z0-9_./-]+)\)',
                  r'<a href="\2">\1</a>', safe)
    return re.sub(r'\b('+REF+r')\b', r'<a href="#\1">\1</a>', safe)


def render(records):
    options = lambda key: ''.join('<option>'+escape(v)+'</option>'
                                  for v in sorted({r['meta'][key] for r in records}))
    cards = []
    for r in records:
        m, i = r['meta'], r['id']
        labels = ' · '.join(f'{k} — {m[k]}' for k in STATES)
        top = (f'<article id="{i}"><div class="meta"><a href="#{i}" aria-label="Link to {i}">{i}</a>'
               f'<span>{escape(m["Subject"])}</span><small>{escape(m["Category"])}</small></div>'
               f'<h2>{escape(r["title"])}</h2><div class="state">{escape(m["Record"])}<br>{escape(labels)}</div>')
        body = ''.join(f'<p><b>{escape(k)}</b> {inline(v)}</p>' for k,v in r['sections'].items())
        extra = ''.join(f'<p><b>{escape(k)}</b> {inline(v)}</p>' for k,v in m.items()
                        if k not in ('Subject','Category','Record',*STATES))
        cards.append(top + body + extra + '</article>')
    template = (BASE / 'page.template.html').read_text()
    return (template.replace('@@count@@', str(len(records))).replace('@@subjects@@', options('Subject'))
            .replace('@@categories@@', options('Category')).replace('@@entries@@', '\n'.join(cards)))


def emit(records, write):
    index = [{k:v for k,v in r.items() if k != 'sections'} for r in records]
    for target, text in [(INDEX, json.dumps(index,ensure_ascii=False,sort_keys=True,indent=2)+'\n'),
                         (PAGE, render(records))]:
        if write:
            target.write_text(text, encoding='utf-8')
        else:
            require(target.exists() and target.read_text()==text, f'{target} is stale. Run python3 tools/decisions.py build')


def declaration(body, changed, known):
    if any(p.startswith((PENDING, ACCEPTED)) and p.endswith('.md') for p in changed):
        return 'Record included'
    for value in re.findall(r'^EDR review: *(.+)$', body or '', re.M):
        value = value.strip()
        if re.fullmatch(r'none (?:-|—) .{8,}', value, re.I) and 'explain why' not in value.lower():
            return value
        if re.fullmatch(REF + r'(?:[, ]+EDR-[0-9]{4,})*', value):
            require(set(re.findall(REF,value)) <= known, 'Unknown EDR in pull request')
            return value
    raise ValueError('Add a decision record, cite EDR IDs or explain "EDR review: none - reason"')


def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()


def report(line):
    print(line)
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
            print(line+'\n',file=f)


def other_queues():
    # Only the central job needs the full family view. Read public trees without executing remote code.
    total = 0
    for repo, branch in [('BetterCPM','1.x'), ('BetterCPM-Banked','main')]:
        key = 'CPMArchives/' + repo
        tree = json.loads(subprocess.check_output(['gh','api',f'repos/{key}/git/trees/{branch}?recursive=1']))
        require(not tree.get('truncated'), f'Incomplete tree for {key}')
        queue = [x['path'] for x in tree['tree'] if x['path'].startswith(PENDING) and x['path'].endswith('.md')]
        total += len(queue)
        report(f'[{key} · {branch}](https://github.com/{key}/tree/{branch}/{PENDING}) · {len(queue)} pending')
        for path in queue:
            report(f'- [{Path(path).name}](https://github.com/{key}/blob/{branch}/{path})')
    return total


def weekly(repo, known, revision='HEAD'):
    report(f'## Weekly decision review · {repo} · {revision}')
    report('Inspect changes without a record first. A reference or explanation still needs human review.')
    output = git('log','--first-parent','--since=8 days ago','--format=%H',revision)
    for sha in output.splitlines():
        files = git('diff-tree','--root','--first-parent','-m','--diff-filter=AM','--no-commit-id','--name-only','-r',sha).splitlines()
        try:
            state = declaration('', files, known)
        except ValueError:
            state = 'Review for a missing decision'
            prs = json.loads(subprocess.check_output(['gh','api',f'repos/{repo}/commits/{sha}/pulls']))
            for pr in prs:
                if not pr.get('merged_at') or pr['base']['repo']['full_name'] != repo:
                    continue
                try:
                    declaration(pr.get('body'), [], known)
                    state = f"Check declaration in PR #{pr['number']}"
                    break
                except ValueError:
                    pass
        report(f'- [{sha[:9]}](https://github.com/{repo}/commit/{sha}) · {len(files)} paths · {state}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['build','check','report','release','ci'],nargs='?',default='check')
    args = parser.parse_args()
    ci = args.command == 'ci'
    event = os.getenv('GITHUB_EVENT_NAME','') if ci else ''
    repo = os.getenv('GITHUB_REPOSITORY','')
    if ci:
        target = os.getenv('GITHUB_BASE_REF') or os.getenv('GITHUB_REF_NAME')
        if target in ('main', '1.x'):
            require(CENTRAL == (repo.endswith('/BetterCPM') and target=='main'), 'Wrong register location')
    pending = read_all(BASE / 'pending', True)
    if CENTRAL:
        records = sorted(read_all(BASE / 'accepted'),key=lambda r:int(r['id'][4:]))
        validate(records,pending)
        require(len(records)>=861, 'Preserve all existing EDRs')
        emit(records,args.command=='build')
        known = {r['id'] for r in records}
    else:
        require(not (BASE/'accepted').exists() and not INDEX.exists(), 'Permanent records belong in BetterCPM')
        require(args.command!='build', 'Run build in BetterCPM')
        with urllib.request.urlopen('https://raw.githubusercontent.com/CPMArchives/BetterCPM/main/docs/engineering/decisions/register.json',timeout=30) as response:
            known = {r['id'] for r in json.load(response)}
        validate([],pending,known)
    report(f'Permanent records checked: {len(known)}. Local candidates pending: {len(pending)}.')
    for r in pending:
        report(f"- [{r['id']}]({PENDING}{r['id']}.md)")
    if event=='pull_request':
        pr = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())['pull_request']
        base, head = pr['base']['sha'], pr['head']['sha']
        files = git('diff','--name-only','--diff-filter=AM',base+'...'+head).splitlines()
        declaration(pr.get('body'),files,known)
        if CENTRAL:
            old = set(git('ls-tree','-r','--name-only',base,ACCEPTED).splitlines())
            require(all((ROOT/p).exists() for p in old), 'Keep old records and record supersession')
    release = args.command=='release' or event=='release' or (ci and (
        os.getenv('GITHUB_REF_TYPE')=='tag' or os.getenv('RELEASE_CHECK')=='true'))
    remote = 0
    if CENTRAL and (release or event in ('schedule','workflow_dispatch') or args.command=='report'):
        remote = other_queues()
    if event in ('schedule','workflow_dispatch') or args.command=='report':
        if not repo:
            repo = 'CPMArchives/BetterCPM' + ('' if CENTRAL else '-Banked')
        weekly(repo,known)
        if CENTRAL:
            weekly(repo, known, 'origin/1.x')
    if release:
        require(not pending and not remote,'Outstanding candidate records require release review')


if __name__ == '__main__':
    main()

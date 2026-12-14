"""Create or verify the release manifest on a build tag."""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

TAG_ENVS = {
    'llvm-project': 'LLVM_TAG',
    'Linx-TileOP-API': 'TILEOP_TAG',
}
SHA = r'[0-9a-f]{40}'
REF_TOKEN = r'[A-Za-z0-9][A-Za-z0-9._/+\-]{0,199}'
SYNC_REPO = re.compile(r'^sync_repo\s+"([^"]+)"\s+"([^"]+)"\s+"([^"]+)"\s*$', re.M)


def git(*args, cwd=None):
    return subprocess.check_output(['git', *args], cwd=cwd).decode('ascii')


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def load_components():
    script = Path(__file__).resolve().with_name('init-src.sh')
    components = {}
    for name, url, branch in SYNC_REPO.findall(script.read_text(encoding='utf-8')):
        require(name not in components, f'Duplicate component in {script.name}: {name}')
        components[name] = (url, branch)
    missing = sorted(set(TAG_ENVS) - set(components))
    require(not missing, f'Release inputs missing from {script.name}: {missing}')
    return components


def safe_ref(name, prefix, label):
    require(re.fullmatch(REF_TOKEN, name), f'Unsafe {label} name: {name!r}')
    require(not name.startswith('refs/'), f'Enter bare {label} name without refs/ prefix: {name}')
    git('check-ref-format', prefix + name)
    return name


def current_branch():
    return os.environ.get('GITHUB_REF_NAME') or git('rev-parse', '--abbrev-ref', 'HEAD').strip()


def fetch_commit(url, ref, expected=None):
    with tempfile.TemporaryDirectory() as tmp:
        git('init', '-q', '--bare', tmp)
        git('fetch', '-q', '--no-tags', '--depth=1', '--filter=tree:0', url, ref, cwd=tmp)
        sha = git('rev-parse', '--verify', 'FETCH_HEAD^{commit}', cwd=tmp).strip()
        require(re.fullmatch(SHA, sha) and expected in (None, sha), 'Component commit mismatch')
        return sha


def resolve_component(name, url, default_branch, raw_tag):
    tag = raw_tag.strip()
    if tag:
        target_ref = 'refs/tags/' + safe_ref(tag, 'refs/tags/', f'{name} tag')
    else:
        target_ref = 'refs/heads/' + safe_ref(default_branch, 'refs/heads/', 'branch')
    if not git('ls-remote', '--refs', url, target_ref).strip():
        ctx = (
            f'\n  workflow branch: {current_branch()}\n'
            f'  resolved repo:   {url}\n'
            f'  default ref:     refs/heads/{default_branch}'
        )
        if tag:
            raise SystemExit(
                f'Tag {tag!r} not found in component {name!r}.{ctx}\n'
                'Tip: re-run from the branch whose repo actually contains this tag.'
            )
        raise SystemExit(f'Default branch {default_branch!r} not found in component {name!r}.{ctx}')
    return target_ref, fetch_commit(url, target_ref)


def write_preview(tag, recipe, resolved):
    md = '\n'.join([
        f'### Release Preparation: `{tag}`',
        '',
        f'- **Build recipe commit**: `{recipe}`',
        '',
        '| Component | Source Ref | Resolved Commit |',
        '| --- | --- | --- |',
        *(f'| `{n}` | `{r}` | `{s}` |' for n, r, s in resolved),
        '',
    ])
    print(md, end='')
    summary_path = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary_path:
        with open(summary_path, 'a', encoding='utf-8') as fh:
            fh.write(md)


def prepare(components, tag, recipe, header_prefix):
    conflict = (
        'locally' if git('tag', '--list', tag).strip()
        else 'on origin' if git('ls-remote', '--refs', 'origin', f'refs/tags/{tag}').strip()
        else None
    )
    require(
        not conflict,
        f'Build tag {tag!r} already exists {conflict}. '
        'Release tags are immutable: delete the old tag explicitly before republishing.',
    )
    resolved = [
        (name, *resolve_component(name, url, branch, os.environ.get(TAG_ENVS.get(name, ''), '')))
        for name, (url, branch) in components.items()
    ]
    body = (
        header_prefix
        + ''.join(f'# source {n} {r}\n' for n, r, _ in resolved)
        + ''.join(f'{n} {s}\n' for n, _, s in resolved)
    )
    write_preview(tag, recipe, resolved)
    git(
        '-c', 'user.name=Release preparation',
        '-c', 'user.email=release@users.noreply.github.com',
        'tag', '-a', '--cleanup=verbatim', '-m', body, tag, recipe,
    )


def verify(components, tag, recipe, header_prefix):
    ref = 'refs/linx-release/verify'
    git('fetch', '-q', '--no-tags', 'origin', f'+refs/tags/{tag}:{ref}')
    require(git('cat-file', '-t', ref) == 'tag\n', 'Annotated tag required')
    header, body = git('cat-file', 'tag', ref).split('\n\n', 1)
    require(header.splitlines()[:3] == [f'object {recipe}', 'type commit', f'tag {tag}'],
            'Wrong tag target or name')
    pattern = (
        re.escape(header_prefix)
        + ''.join(rf'# source {re.escape(name)} (refs/(?:heads|tags)/{REF_TOKEN})\n' for name in components)
        + ''.join(rf'{re.escape(name)} ({SHA})\n' for name in components)
    )
    match = re.fullmatch(pattern, body)
    require(match, 'Malformed or incomplete release manifest')
    groups = match.groups()
    count = len(components)
    for (name, (url, _)), source_ref, pin in zip(components.items(), groups[:count], groups[count:]):
        if source_ref.startswith('refs/tags/'):
            safe_ref(source_ref[len('refs/tags/'):], 'refs/tags/', f'{name} tag')
            fetch_commit(url, source_ref, pin)
        else:
            safe_ref(source_ref[len('refs/heads/'):], 'refs/heads/', 'branch')
            fetch_commit(url, pin, pin)
    print(body.split('\n', 2)[2], end='')


def main(mode):
    components = load_components()
    tag = safe_ref(os.environ['BUILD_TAG'].strip(), 'refs/tags/', 'build_tag')
    require(tag.startswith('v'), 'Expected v* build tag')
    recipe = git('rev-parse', 'HEAD').strip()
    require(recipe == os.environ['GITHUB_SHA'], 'Wrong recipe checkout')
    header_prefix = f'linx-build-v1\nrecipe {recipe}\n'

    if mode == 'prepare':
        prepare(components, tag, recipe, header_prefix)
    elif mode == 'verify':
        verify(components, tag, recipe, header_prefix)
    else:
        raise SystemExit(f'Unknown mode: {mode}')


if __name__ == '__main__':
    main(sys.argv[1])

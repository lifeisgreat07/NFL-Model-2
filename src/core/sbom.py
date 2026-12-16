"""The software bill of materials (Stage 118 item 43): every third-party package and GitHub Action the project runs,
with the exact version and the hashes or commit it is pinned to, in CycloneDX 1.5 JSON.

Read from what the project already pins rather than from an installed environment, so the list is the one CI installs:

- `requirements.lock` (what the runs and the site build install, `scope: required`) and `requirements-dev.lock`
  (what the tests add, `scope: optional`): each `name==version` with its `--hash=sha256:` lines, and the
  environment marker for a package only some platforms install;
- every `uses: owner/action@<40-hex commit> # vX.Y.Z` in `.github/workflows/`, as `pkg:github/owner/action@<commit>`.

The file is built from those inputs alone: the same inputs give the same bytes (the serial number is derived from
them), so a changed SBOM always means a changed pin. The site build publishes it at `sbom.cdx.json`
(src/site/build.py) and the Operations page links to it.

    python -m src.core.sbom --out sbom.cdx.json
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
LOCKS = (('requirements.lock', 'required'), ('requirements-dev.lock', 'optional'))
PACKAGE = re.compile(r'^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)\s*(?:;\s*([^\\]+?))?\s*\\?\s*$')
HASH = re.compile(r'--hash=sha256:([0-9a-f]{64})')
ACTION = re.compile(r'uses:\s*([\w.-]+/[\w./-]+)@([0-9a-f]{40})(?:\s*#\s*(v[\w.-]+))?')


def lock_packages(text: str, scope: str) -> list[dict[str, Any]]:
    """Each `name==version` of a uv/pip-compile lock, with its sha256 hashes and any environment marker."""
    out: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in text.splitlines():
        m = PACKAGE.match(line)
        if m:
            name, version, marker = m.group(1).lower().replace('_', '-'), m.group(2), m.group(3)
            current = {'type': 'library', 'name': name, 'version': version, 'scope': scope,
                       'purl': f'pkg:pypi/{name}@{version}', 'hashes': []}
            if marker:
                current['properties'] = [{'name': 'python:environment_marker', 'value': marker.strip()}]
            out.append(current)
            continue
        if current is not None:
            current['hashes'].extend({'alg': 'SHA-256', 'content': h} for h in HASH.findall(line))
    return out


def workflow_actions(folder: Path) -> list[dict[str, Any]]:
    """Each action pinned to a commit in the workflows, once, with the release its comment names."""
    seen: dict[tuple[str, str], dict[str, Any]] = {}
    for wf in sorted(folder.glob('*.yml')):
        for name, commit, release in ACTION.findall(wf.read_text(encoding='utf-8')):
            key = (name.lower(), commit)
            if key not in seen:
                seen[key] = {'type': 'application', 'name': name.lower(), 'version': release or commit,
                             'scope': 'required', 'purl': f'pkg:github/{name.lower()}@{commit}',
                             'hashes': [{'alg': 'SHA-1', 'content': commit}],
                             'properties': [{'name': 'github:workflows', 'value': wf.name}]}
            else:
                prop = seen[key]['properties'][0]
                names = prop['value'].split(', ')
                if wf.name not in names:
                    prop['value'] = ', '.join(sorted(names + [wf.name]))
    return sorted(seen.values(), key=lambda c: (c['name'], c['purl']))


def bom(root: Path = ROOT) -> dict[str, Any]:
    components = []
    for lock, scope in LOCKS:
        path = root / lock
        if path.exists():
            components += lock_packages(path.read_text(encoding='utf-8'), scope)
    components = sorted(components, key=lambda c: (c['name'], c['version'], c['scope']))
    components += workflow_actions(root / '.github' / 'workflows')
    for c in components:
        c['bom-ref'] = c['purl'] + ('' if c['scope'] == 'required' else '#dev')
    digest = hashlib.sha256(json.dumps(components, sort_keys=True).encode('utf-8')).hexdigest()
    return {'bomFormat': 'CycloneDX', 'specVersion': '1.5',
            'serialNumber': f'urn:uuid:{uuid.UUID(digest[:32])}', 'version': 1,
            'metadata': {'component': {'type': 'application', 'name': 'sportalytics',
                                       'purl': 'pkg:github/lifeisgreat07/nfl-model-2'},
                         'properties': [{'name': 'inputs', 'value': 'requirements.lock, requirements-dev.lock, '
                                                                    '.github/workflows/*.yml'}]},
            'components': components}


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description='Write the software bill of materials')
    ap.add_argument('--out', default='sbom.cdx.json')
    args = ap.parse_args(argv)
    doc = bom()
    Path(args.out).write_text(json.dumps(doc, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f"wrote {args.out}: {len(doc['components'])} components")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

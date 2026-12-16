"""The credential rotation runbook (Stage 118 item 45) covers every credential the register lists.

Run with: pytest tests/test_token_rotation.py -v
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNBOOK = ROOT / 'docs' / 'runbooks' / 'token-rotation.md'


def sections():
    text = RUNBOOK.read_text(encoding='utf-8')
    return {m.group(1): body for m, body in zip(re.finditer(r'^## (.+)$', text, re.M),
                                                 re.split(r'^## .+$', text, flags=re.M)[1:])}


def test_every_registered_credential_has_its_steps():
    listed = [c['name'] for c in json.loads((ROOT / '.github' / 'credentials.json').read_text(encoding='utf-8'))['credentials']]
    got = sections()
    assert sorted(got) == sorted(listed), 'a credential in the register has no section here, or the reverse'
    for name, body in got.items():
        for part in ('**Routine renewal**', '**Check it worked:**', '**If it leaks'):
            assert part in body, f'{name}: no {part}'
        assert 'credentials.json' in body, f'{name}: the steps do not say to record the new expiry date'


def test_the_register_points_here():
    about = json.loads((ROOT / '.github' / 'credentials.json').read_text(encoding='utf-8'))['_about']
    assert 'docs/runbooks/token-rotation.md' in about

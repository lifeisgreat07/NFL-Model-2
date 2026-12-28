"""README badges, kept current by the site build (Stage 123 item 85).

Each badge is a Shields.io "endpoint" file published with the site at badges/<name>.json; README.md shows it
through img.shields.io, which reads the file. Only figures the build can work out from the repository itself:

- mutation: the cases in the committed mutation corpus (tests/mutation/cases/);
- workflows: the CI workflows in .github/workflows/;
- nfl-log-loss: this season's graded NFL picks, the board's lead model (Model B where it had a number, else
  Model A) beside the betting market, log loss on the games the market priced (lower is better).

A figure that cannot be worked out is left out, never guessed: its file is not written, and Shields shows the
badge as unavailable.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BADGES = ('mutation', 'workflows', 'nfl-log-loss')


def _badge(label: str, message: str, color: str = 'blue') -> dict[str, Any]:
    return {'schemaVersion': 1, 'label': label, 'message': message, 'color': color}


def _ll(p: float, won: int) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return -math.log(p if won else 1 - p)


def nfl_log_loss(root: Path = ROOT) -> tuple[int, float, float] | None:
    """(games, lead model's log loss, market's) over the latest season's graded NFL picks the market priced."""
    files = list((root / 'results' / 'nfl').glob('*_week*_graded.json'))
    seasons = sorted({int(m.group(1)) for f in files if (m := re.match(r'(\d+)_week\d+_graded$', f.stem))})
    if not seasons:
        return None
    model, market = [], []
    for f in files:
        if not f.stem.startswith(f'{seasons[-1]}_week'):
            continue
        for g in json.loads(f.read_text(encoding='utf-8')):
            won, m = g.get('actual_home_win'), g.get('market_prob_home')
            p = g.get('model_b_home_win_prob')
            p = g.get('model_a_home_win_prob') if p is None else p
            if won in (0, 1) and m is not None and p is not None:
                model.append(_ll(float(p), int(won)))
                market.append(_ll(float(m), int(won)))
    if not model:
        return None
    return len(model), sum(model) / len(model), sum(market) / len(market)


def badges(root: Path = ROOT) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    cases = sum(len(json.loads(f.read_text(encoding='utf-8'))['cases'])
                for f in (root / 'tests' / 'mutation' / 'cases').glob('*.json'))
    if cases:
        out['mutation'] = _badge('mutation cases', f'{cases:,}')
    workflows = len(list((root / '.github' / 'workflows').glob('*.yml')))
    if workflows:
        out['workflows'] = _badge('CI workflows', str(workflows))
    nfl = nfl_log_loss(root)
    if nfl:
        n, model, market = nfl
        out['nfl-log-loss'] = _badge('NFL log loss, model vs market', f'{model:.3f} vs {market:.3f} ({n} games)',
                                     'green' if model <= market else 'orange')
    return out


def add_badges(out: Path, root: Path = ROOT) -> list[str]:
    folder = out / 'badges'
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, badge in badges(root).items():
        (folder / f'{name}.json').write_text(json.dumps(badge) + '\n', encoding='utf-8')
        written.append(name)
    return written

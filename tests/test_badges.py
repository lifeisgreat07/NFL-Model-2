"""README badges, kept current by the site build (Stage 123 item 85): src/site/badges.py.

Run with: pytest tests/test_badges.py -v
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from src.site import badges

ROOT = Path(__file__).resolve().parents[1]


def repo(tmp_path: Path, graded: dict[str, list[dict]] | None = None) -> Path:
    (tmp_path / 'tests' / 'mutation' / 'cases').mkdir(parents=True)
    (tmp_path / 'tests' / 'mutation' / 'cases' / 'a.json').write_text(json.dumps({'cases': [{}, {}]}), encoding='utf-8')
    (tmp_path / 'tests' / 'mutation' / 'cases' / 'b.json').write_text(json.dumps({'cases': [{}]}), encoding='utf-8')
    (tmp_path / '.github' / 'workflows').mkdir(parents=True)
    for n in ('x.yml', 'y.yml'):
        (tmp_path / '.github' / 'workflows' / n).write_text('on: {}\n', encoding='utf-8')
    (tmp_path / 'results' / 'nfl').mkdir(parents=True)
    for name, rows in (graded or {}).items():
        (tmp_path / 'results' / 'nfl' / name).write_text(json.dumps(rows), encoding='utf-8')
    return tmp_path


def g(won, a, b=None, m=None):
    return {'actual_home_win': won, 'model_a_home_win_prob': a, 'model_b_home_win_prob': b, 'market_prob_home': m}


def test_the_counts_come_from_the_repository_itself(tmp_path):
    out = badges.badges(repo(tmp_path))
    assert out['mutation']['message'] == '3' and out['workflows']['message'] == '2'
    assert all(b['schemaVersion'] == 1 for b in out.values())


def test_the_nfl_badge_is_the_latest_seasons_lead_model_against_the_market_on_priced_games(tmp_path):
    root = repo(tmp_path, {'2025_week1_graded.json': [g(1, 0.9, None, 0.1)],
                           '2026_week1_graded.json': [g(1, 0.4, 0.7, 0.6), g(0, 0.3, None, 0.4), g(None, 0.5, 0.5, 0.5),
                                                      g(1, 0.6, 0.6, None)]})
    n, model, market = badges.nfl_log_loss(root)
    assert n == 2
    assert abs(model - (-math.log(0.7) - math.log(0.7)) / 2) < 1e-12
    assert abs(market - (-math.log(0.6) - math.log(0.6)) / 2) < 1e-12
    msg = badges.badges(root)['nfl-log-loss']
    assert msg['message'] == f'{model:.3f} vs {market:.3f} (2 games)' and msg['color'] == 'green'


def test_a_figure_that_cannot_be_worked_out_is_left_out(tmp_path):
    out = badges.badges(repo(tmp_path))
    assert 'nfl-log-loss' not in out
    written = badges.add_badges(tmp_path / '_site', repo(tmp_path / 'r'))
    assert written == ['mutation', 'workflows'] and not (tmp_path / '_site' / 'badges' / 'nfl-log-loss.json').exists()


def test_the_site_build_publishes_them():
    src = (ROOT / 'src' / 'site' / 'build.py').read_text(encoding='utf-8')
    body = src[src.index('def build_site('):src.index('def report(')]
    assert 'add_badges(out)' in body

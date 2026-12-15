"""The NFL's strict typing ratchet (Stage 117 item 35).

`mypy --strict` gates src/core, src/site and the day sports, which were written typed. The NFL's modules were not:
on 2026-12-13 they held 348 strict errors in 24 of 33 files. Fixing them all at once would be a large change to the
weekly run for no behaviour; so run-tests.yml checks the NFL modules that pass, and every other one is named below.

The list below only shrinks. A new NFL module is checked strictly from its first commit (it cannot be left off both
lists), and one made clean moves from the list here to the step in run-tests.yml. Research scripts in
src/sports/nfl/research/ are one-off and not on either list.

Run with: pytest tests/test_nfl_strict.py -v
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NFL = ROOT / 'src' / 'sports' / 'nfl'

#: Not strict yet, 2026-12-13 (errors then). Shrink this list; never grow it.
NOT_YET = {
    'canary': 29, 'check_build': 19, 'check_drift': 25, 'data_loader': 6, 'data_quality': 23,
    'generate_dashboard': 35, 'model_lab': 22, 'nfl_schedule_probe': 13, 'ratings_engine': 8, 'recent_runs': 13,
    'schema_check': 12, 'simulate_season': 10, 'team_news': 20, 'tv_channels': 25, 'weekend_refresh': 26,
    'weekly_summary': 17, 'weekly_update': 22,
}


def strict_step():
    text = (ROOT / '.github' / 'workflows' / 'run-tests.yml').read_text(encoding='utf-8')
    step = text[text.index("- name: Type-check the NFL's strict modules strictly"):]
    line = next(x for x in step.splitlines() if 'python -m mypy --strict' in x)
    return set(re.findall(r'src/sports/nfl/(\w+)\.py', line))


def test_every_nfl_module_is_strict_or_named_as_not_yet():
    modules = {p.stem for p in NFL.glob('*.py')}
    checked = strict_step()
    assert not checked & set(NOT_YET), f'on both lists: {sorted(checked & set(NOT_YET))}'
    assert modules - checked - set(NOT_YET) == set(), \
        f'an NFL module no strict check reads: {sorted(modules - checked - set(NOT_YET))} (add it to run-tests.yml)'
    assert set(NOT_YET) <= modules and checked <= modules, 'a name that is no longer a module'


def test_the_not_yet_list_only_shrinks():
    # 17 on 2026-12-13. Lower this number as modules move to the strict step; a higher one means it grew.
    assert len(NOT_YET) <= 17
    assert len(strict_step()) >= 16

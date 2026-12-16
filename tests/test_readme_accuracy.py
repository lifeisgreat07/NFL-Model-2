"""README.md is the recruiter-facing front page, held to the same rule as
CLAUDE.md: it may not name a path that is not there.

It had gone stale in exactly the ways a front page does, and none of it was
visible from inside the repo because nothing checked:

- its fifth line said "see METHODOLOGY.md" for the backtest numbers. There
  has never been a METHODOLOGY.md in this repository. src/sports/nfl/research/tune_qb_shrink_k.py
  had already noticed and written that down; two other files went on pointing
  at it anyway, and so did the README;
- the repo layout named `dashboard.html`, a file that does not exist -- the
  generated dashboard is `index.html`;
- it said `backtest.py` was something you should "add your own copy" of, and
  that `generate_dashboard.py` "isn't built yet". Both have existed for
  stages. A reader following the README would conclude the project is less
  finished than it is.

The numeric claims in the recruiter section are checked against the thing
they describe rather than restated, so "six CI workflows" cannot survive a
seventh being added.
"""

import re
import sys
from pathlib import Path

import pytest

from src.core.template_parts import JOINED_TEMPLATE

REPO = Path(__file__).resolve().parents[1]
README = REPO / 'README.md'
TEXT = README.read_text(encoding='utf-8')
#: Stage 89 item 5: the operations detail (repo layout, running it, the
#: settings table) moved out of the README to here, and is held the same way.
OPS = REPO / 'docs' / 'operations.md'
OPS_TEXT = OPS.read_text(encoding='utf-8')

WORDS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6,
         'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'eleven': 11,
         'twelve': 12, 'thirteen': 13, 'fourteen': 14, 'fifteen': 15, 'sixteen': 16,
         'seventeen': 17, 'eighteen': 18, 'nineteen': 19, 'twenty': 20, 'thirty': 30, 'forty': 40, 'fifty': 50}


def number_word(word):
    """'Twenty' is 20 and 'Twenty-one' is 21; None for anything else."""
    parts = word.lower().split('-')
    if len(parts) == 1:
        return WORDS.get(parts[0])
    if len(parts) == 2 and parts[0] in ('twenty', 'thirty', 'forty', 'fifty') and WORDS.get(parts[1], 10) < 10:
        return WORDS[parts[0]] + WORDS[parts[1]]
    return None


def _looks_like_a_path(token):
    if any(c in token for c in ' *<>|$(){}'):
        return False
    return token.endswith(('.py', '.yml', '.md', '.json', '.html', '.csv'))


def test_every_path_the_readme_names_in_prose_exists():
    """Backticked paths. The same guard CLAUDE.md, docs/context.md and
    docs/index.md are already held to -- a front page that points at a file
    which is not there is worse than one that says nothing, because the reader
    assumes the omission is theirs."""
    missing = sorted({t for t in re.findall(r'`([^`\n]+)`', TEXT)
                      if _looks_like_a_path(t) and not (REPO / t).exists()})
    assert not missing, f"README.md names {len(missing)} path(s) that do not exist: {missing}"


def _layout_paths():
    """Walk the ``` block under '## Repo layout', tracking the directory a
    line is indented under. A bare `config.py` under `src/sports/nfl/` means
    `src/sports/nfl/config.py`, and checking it as a top-level file would pass while
    meaning nothing."""
    block = re.search(r'## Repo layout\s*\n```\n(.*?)\n```', OPS_TEXT, re.S)
    assert block, "docs/operations.md has no '## Repo layout' code block to check"
    prefix = ''
    found = []
    for line in block.group(1).splitlines():
        if not line.strip():
            continue
        indented = line[:1].isspace()
        token = line.strip().split()[0].rstrip(',')
        if not indented:
            prefix = token if token.endswith('/') else ''
        if token.endswith('/'):
            # A directory indented under another, like case-studies/ under
            # docs/, is a path inside it, the same as a file would be.
            found.append(prefix + token if indented else token)
        elif _looks_like_a_path(token):
            found.append(prefix + token)
    assert found, "the repo layout block parsed to nothing; the parser is broken, not the README"
    return found


def test_every_path_in_the_repo_layout_exists():
    """This is the check that would have caught `dashboard.html`: a layout
    diagram is read as a map of the project, and a wrong entry sends someone
    looking for a file that was renamed three stages ago."""
    missing = sorted({p for p in _layout_paths() if not (REPO / p).exists()})
    assert not missing, f"README.md's repo layout names {len(missing)} path(s) that do not exist: {missing}"


def test_nothing_in_the_repo_points_at_a_methodology_file_that_is_not_there():
    """Scoped to pointer phrasings ("see METHODOLOGY.md", "in METHODOLOGY.md")
    on purpose. Writing down that the file never existed is how the mistake
    stays fixed; this must ban the dangling pointer without banning the
    explanation of it."""
    if (REPO / 'METHODOLOGY.md').exists():
        pytest.skip("METHODOLOGY.md exists, so pointing at it is fine")
    pattern = re.compile(r'\b(?:see|in|per)\s+"?METHODOLOGY\.md', re.I)
    me = Path(__file__).resolve()
    offenders = []
    for path in REPO.rglob('*'):
        if not path.is_file() or path.suffix not in {'.py', '.md', '.yml', '.html'}:
            continue
        if any(part in {'.git', '__pycache__', '.pytest_cache'} for part in path.parts):
            continue
        # This file states the rule, so it necessarily contains the pattern the
        # rule bans. Caught on the first run: the guard's own docstring was its
        # only offender. Excluding it is the honest fix -- the alternative is
        # describing the banned string obliquely enough to dodge your own
        # regex, which makes the rule harder to read to protect the checker.
        if path.resolve() == me:
            continue
        if pattern.search(path.read_text(encoding='utf-8', errors='ignore')):
            offenders.append(str(path.relative_to(REPO)).replace('\\', '/'))
    assert not offenders, (
        f"these files send the reader to a METHODOLOGY.md that does not exist: "
        f"{sorted(offenders)}. Either write the file or repoint them at the "
        f"dashboard's Methodology page")


def test_the_recruiter_section_comes_before_the_statistical_detail():
    """It exists for someone who will give the page thirty seconds. Below the
    ridge regression and the log-loss table it may as well not be there."""
    overview = TEXT.find('## What it demonstrates')
    assert overview != -1, "README.md has no '## What it demonstrates' section"
    detail = TEXT.find('## Current model')
    assert detail != -1, "README.md has no '## Current model' section"
    assert overview < detail, (
        "the recruiter overview sits below the model detail; it is meant to be "
        "the first thing on the page after the headline")


def test_the_workflow_count_it_states_is_the_real_one():
    m = re.search(r'\*\*([\w-]+) CI workflows\*\*', TEXT)
    assert m, "README.md no longer states a CI workflow count in the expected format"
    claimed = number_word(m.group(1))
    assert claimed is not None, f"unrecognised number word in README.md: {m.group(1)!r}"
    real = len(list((REPO / '.github' / 'workflows').glob('*.yml')))
    assert claimed == real, (
        f"README.md claims {claimed} CI workflows; .github/workflows/ holds {real}")


def test_the_mutation_case_count_it_states_is_the_real_one():
    # It says "case files" because that is what this counts. Until 2026-09-22
    # the README said "N cases" while this counted FILES (one per subject,
    # each holding several cases), so every new case file forced a bump of a
    # number that meant something else.
    #
    # Since 2026-10-05 (Stage 49 item 23) it states a FLOOR, "over N", with N
    # a multiple of 25, instead of the exact figure. An exact figure moved
    # with every new case file, so every two open branches that each added
    # one conflicted on this line. The floor must still be true (N below the
    # real count) and must not go stale (the real count at most 50 above it),
    # so a bump is due about once every 25 to 50 case files, not every one.
    m = re.search(r'`tests/mutation/`,\s*over (\d+)\s*case files', TEXT)
    assert m, "README.md no longer states a mutation case count in the expected format"
    claimed = int(m.group(1))
    real = len(list((REPO / 'tests' / 'mutation' / 'cases').glob('*.json')))
    assert claimed % 25 == 0, f"README.md's case-file floor {claimed} is not a multiple of 25"
    assert claimed < real, (
        f"README.md claims over {claimed} mutation case files; tests/mutation/cases/ holds {real}")
    assert real - claimed <= 50, (
        f"README.md claims over {claimed} mutation case files; tests/mutation/cases/ holds "
        f"{real}, so the floor is stale -- raise it to the largest multiple of 25 below {real}")


def test_the_dashboard_link_matches_the_one_verification_md_uses():
    """Two documents each carrying the published URL is two chances to be
    wrong, and the wrong one is a dead link on the page a recruiter opens
    first. They do not have to be the only copies; they do have to agree."""
    def _links(text):
        return set(re.findall(r'https://[\w.-]+\.github\.io/[\w.-]+/?', text))
    readme = _links(TEXT)
    assert readme, "README.md no longer links the live dashboard"
    verification = _links((REPO / 'VERIFICATION.md').read_text(encoding='utf-8'))
    assert verification, "VERIFICATION.md no longer links the live dashboard"
    assert readme == verification, (
        f"README.md and VERIFICATION.md point at different dashboards: "
        f"{sorted(readme)} vs {sorted(verification)}")


# --- Stage 7: the model section and the results table ----------------------

TEMPLATE = JOINED_TEMPLATE

# README row label -> Methodology row label. The README uses shorter names;
# the numbers must be identical.
RESULT_ROWS = {
    'Coin flip': 'Coin flip',
    'Home team always wins': 'Home team always wins',
    'Model A (football only)': 'Model A &mdash; live, 4 features, weekly refit',
    'Vegas market alone': 'Vegas market alone',
    'Model B (+ market)': 'Model B &mdash; live, 4 features + market, weekly refit',
}


def readme_results(text):
    """{label: [cells]} from the README's results table."""
    rows = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if cells and cells[0] in RESULT_ROWS:
            rows[cells[0]] = cells[1:]
    return rows


def methodology_results(html):
    """{label: [cells]} from the Methodology page's backtest table."""
    block = re.search(r'Backtest results: .*?<tbody>(.*?)</tbody>', html, re.S)
    assert block, "the Methodology backtest table was not found; the matcher is broken"
    rows = {}
    for tr in re.findall(r'<tr>(.*?)</tr>', block.group(1), re.S):
        cells = [re.sub(r'<[^>]+>', '', c).strip() for c in re.findall(r'<td[^>]*>(.*?)</td>', tr, re.S)]
        rows[cells[0]] = cells[1:]
    return rows


def test_the_results_table_matches_the_methodology_page():
    """The README's first table went stale once already: from 2026-08-17 it
    showed figures from before the QB leak fix and the shrinkage revert,
    while the dashboard had moved on. It is now held to the page's table,
    which is the published source."""
    readme = readme_results(TEXT)
    page = methodology_results(TEMPLATE.read_text(encoding='utf-8'))
    assert set(readme) == set(RESULT_ROWS), f"README results rows found: {sorted(readme)}"
    for mine, theirs in RESULT_ROWS.items():
        assert theirs in page, f"the Methodology table has no row {theirs!r}"
        assert readme[mine] == page[theirs], (
            f"README row {mine!r} says {readme[mine]}, Methodology says {page[theirs]}")


def test_the_table_check_notices_a_drifted_figure():
    """Synthetic, so the failing branch stays reachable while the two agree."""
    moved = TEXT.replace('| Model A (football only) | 62.7% |', '| Model A (football only) | 62.6% |')
    assert moved != TEXT, "the synthetic edit found nothing to change"
    page = methodology_results(TEMPLATE.read_text(encoding='utf-8'))
    assert readme_results(moved)['Model A (football only)'] != page[RESULT_ROWS['Model A (football only)']]


def test_the_model_version_it_names_is_the_live_one():
    from src.sports.nfl.config import MODEL_VERSION
    m = re.search(r'## Current model \(v([\d.]+)\)', TEXT)
    assert m, "README.md no longer names the model version in its section heading"
    assert m.group(1) == MODEL_VERSION, f"README says v{m.group(1)}, config says {MODEL_VERSION}"


def test_the_case_study_count_it_states_is_the_real_one():
    m = re.search(r'\*\*Case studies of what went wrong.*?\*\* (\w+)\s+write-ups', TEXT, re.S)
    assert m, "README.md no longer states a case-study count in the expected format"
    claimed = WORDS.get(m.group(1).lower())
    real = len([p for p in (REPO / 'docs' / 'case-studies').glob('*.md') if p.name != 'README.md'])
    assert claimed == real, f"README.md claims {m.group(1)} case studies; docs/case-studies/ holds {real}"


BADGE_URL = 'https://img.shields.io/endpoint?url=https%3A%2F%2Flifeisgreat07.github.io%2FNFL-Model-2%2Fbadges%2F'


def test_each_badge_is_one_the_site_build_publishes():
    from src.site.badges import BADGES
    shown = re.findall(re.escape(BADGE_URL) + r'([\w-]+)\.json\)', TEXT)
    assert shown and sorted(shown) == sorted(BADGES), shown


def test_every_image_it_shows_exists():
    images = re.findall(r'!\[[^\]]*\]\(([^)]+)\)', TEXT)
    assert images, "README.md shows no images; the matcher may be broken"
    # Stage 123 item 85: a badge is the one image from outside, and only one the site build publishes.
    images = [i for i in images if not i.startswith(BADGE_URL)]
    missing = [i for i in images if not (REPO / i).exists()]
    assert not missing, f"README.md shows images that are not in the repository: {missing}"


if __name__ == '__main__':
    sys.exit(pytest.main([__file__, '-v']))


def test_it_describes_the_backtest_the_code_runs():
    """Stage 25 item 2. README said the backtest was 'never trained on the
    season being evaluated'; backtest() refits every week on strictly earlier
    games, which include the earlier weeks of that season. The README now
    says so, and this ties the sentence to the default it describes."""
    import inspect

    from src.sports.nfl.research import backtest
    default = inspect.signature(backtest.backtest).parameters['refit_every_n_weeks'].default
    assert default == 1, f'backtest() now refits every {default} weeks -- update README'
    flat = ' '.join(TEXT.split())
    assert 'never trained on the season' not in flat
    assert 'which include the earlier weeks of the season being evaluated' in flat
    assert 'refit every week as the live system is' in flat


def test_running_the_tests_says_what_the_suite_needs():
    """Stage 29, from the 2026-09-28 audit. "Running the tests" said to
    install requirements-dev.txt alone, which does not install pandas or
    anything else the suite imports, and said nothing of node, without which
    every test that runs the page's JavaScript skips. It now installs both
    requirement files, runs the linter CI runs, and names the Python and
    node versions -- each held here to the file that decides it."""
    flat = ' '.join(OPS_TEXT.split())
    assert 'pip install -r requirements.txt -r requirements-dev.txt' in OPS_TEXT
    assert 'ruff check .' in OPS_TEXT, "docs/operations.md no longer runs the linter run-tests.yml runs"
    python = (REPO / '.python-version').read_text(encoding='utf-8').strip()
    assert f'needs Python {python}' in flat, f"README's Python version is not .python-version's {python}"
    workflow = (REPO / '.github' / 'workflows' / 'run-tests.yml').read_text(encoding='utf-8')
    node = re.search(r"node-version:\s*'(\d+)'", workflow).group(1)
    assert f'node {node}' in flat, f"README's node version is not run-tests.yml's {node}"


def test_the_licence_is_the_one_the_readme_names():
    """Stage 29: Mark chose MIT (2026-09-29). The README's Licence section and
    the LICENSE file must agree, and the section must keep saying what the
    licence does not cover."""
    licence = (REPO / 'LICENSE').read_text(encoding='utf-8')
    assert licence.startswith('MIT License'), 'LICENSE is not the MIT licence'
    assert 'Permission is hereby granted, free of charge' in licence
    flat = ' '.join(TEXT.split())
    assert 'under the MIT licence ([LICENSE](LICENSE))' in flat
    assert "nflverse's data, the team logos loaded from ESPN" in flat



ENV_READ_RE = re.compile(r"""os\.environ\.get\(\s*['"]([A-Z][A-Z0-9_]+)['"]""")
ENV_CONST_RE = re.compile(r"""^[A-Z_]*_ENV\s*=\s*['"]([A-Z][A-Z0-9_]+)['"]""", re.M)


def env_vars_read(sources):
    """Every environment variable a module reads by name, directly or through
    a module-level `*_ENV = 'NAME'` constant."""
    found = set()
    for text in sources:
        found |= set(ENV_READ_RE.findall(text)) | set(ENV_CONST_RE.findall(text))
    return found


def test_every_environment_variable_the_code_reads_is_documented():
    """Stage 32 item 19, from the 2026-09-29 re-audit: the variables were
    known only to the code that read them. Enumerated from src/, so the next
    one fails here instead of waiting for someone to notice."""
    sources = [p.read_text(encoding='utf-8') for p in (REPO / 'src').rglob('*.py')]
    found = env_vars_read(sources)
    assert len(found) >= 3, f'the scan found only {sorted(found)}; it has gone blind'
    missing = sorted(v for v in found if f'`{v}`' not in OPS_TEXT)
    assert not missing, f"docs/operations.md's settings table does not name {missing}"


def test_the_environment_scan_sees_both_spellings():
    """Synthetic, so both branches of the scan stay exercised."""
    got = env_vars_read(["x = os.environ.get('ALPHA_DIR', '')",
                         "BETA_ENV = 'BETA_CACHE'\nvalue = os.environ.get(BETA_ENV)"])
    assert got == {'ALPHA_DIR', 'BETA_CACHE'}


def test_the_decision_count_it_states_is_the_real_one():
    """Stage 89 item 9: "six decisions" had become seven records
    (docs/decisions/0007, Spotter's) with the README still saying six."""
    m = re.search(r'the (\w+) decisions the rest rests on', TEXT)
    assert m, 'README.md no longer states how many decision records there are'
    records = sorted((REPO / 'docs' / 'decisions').glob('[0-9][0-9][0-9][0-9]-*.md'))
    assert number_word(m.group(1)) == len(records), (
        f'README.md says {m.group(1)} decisions; docs/decisions/ holds {len(records)}')


def test_operations_and_the_docs_landing_page_are_linked_from_the_readme():
    """Stage 89 items 5 and 7: what left the README is one link away."""
    for link in ('](docs/operations.md)', '](docs/README.md)', '](CHANGELOG.md)'):
        assert link in TEXT, f'README.md does not link {link[2:-1]}'
    assert (REPO / 'docs' / 'README.md').exists() and (REPO / 'CHANGELOG.md').exists()


def test_the_readme_is_short_enough_to_read():
    """Stage 89 item 5: about 150 lines; the operations detail lives in docs/operations.md."""
    assert len(TEXT.splitlines()) <= 170, f'README.md is {len(TEXT.splitlines())} lines'

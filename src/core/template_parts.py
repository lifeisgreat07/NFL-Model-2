"""
The dashboard template, kept as parts and joined into one page.

Stage 33 item 26. Until 2026-10-03 the page's template was one file of
some 6,500 lines: stylesheet, markup and script together. It now lives
under src/dashboard/ as a shell, page.html, and the parts it includes:

    page.html    the document: head, the small theme script, the closing tags
    styles.css   the main stylesheet, the body of the first <style> element
    body.html    the markup between the theme script and the main script
    app.js       the main script, the body of the last <script> element

A line in page.html that reads exactly

    {% include "styles.css" %}

is replaced by that part's text, which ends with its own newline. Nothing
else is expanded: no nesting, no other syntax. The joined text is the same
template the generator always filled, byte for byte (proved when the parts
were cut, and held by tests/test_template_parts.py), so the page it builds
is unchanged.

The generator joins the parts. The tests read the joined text through
read_template(), or through JOINED_TEMPLATE where a test was written
against a path and calls read_text() on it. The JavaScript harnesses use
tests/template_source.js, which joins the same way and is held to this
module by a test.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD_DIR = ROOT / 'src' / 'dashboard'
SHELL = 'page.html'

#: The whole of the include syntax: one directive, alone on its line, with
#: the line's own newline (a CRLF checkout included).
INCLUDE_LINE = re.compile(r'^\{% include "([A-Za-z0-9_.-]+)" %\}\r?\n', re.M)
DIRECTIVE = '{% include'


def includes(shell_text: str) -> list[str]:
    """The part names the shell includes, in order."""
    return INCLUDE_LINE.findall(shell_text)


def join(shell_text: str, read_part: Callable[[str], str]) -> str:
    """The shell with each include line replaced by its part's text.

    read_part(name) returns a part's text. A part included twice, a part
    without its final newline, or a directive that is not alone on its own
    line is an error, not a guess: the join has to give back one page."""
    names = includes(shell_text)
    if len(names) != len(set(names)):
        raise ValueError(f"a part is included more than once: {names}")
    if shell_text.count(DIRECTIVE) != len(names):
        raise ValueError("page.html has an include directive that is not alone on its own line")

    def expand(m: re.Match[str]) -> str:
        part = read_part(m.group(1))
        if not part.endswith('\n'):
            raise ValueError(f"part {m.group(1)} does not end with a newline")
        return part

    return INCLUDE_LINE.sub(expand, shell_text)


def part_paths(directory: Path = DASHBOARD_DIR) -> list[Path]:
    """Every file in the dashboard directory: the shell and its parts."""
    return sorted(p for p in directory.iterdir() if p.is_file())


def read_template(directory: Path = DASHBOARD_DIR) -> str:
    """The template, joined, as the generator fills it.

    Every file in the directory must be the shell or a part the shell
    includes: a stray file would be a part someone believes is on the page."""
    shell = (directory / SHELL).read_text(encoding='utf-8')
    names = includes(shell)
    present = {p.name for p in part_paths(directory)} - {SHELL}
    if present != set(names):
        raise ValueError(
            f"{directory.name}/ holds {sorted(present)} but {SHELL} includes {names}")
    return join(shell, lambda name: (directory / name).read_text(encoding='utf-8'))


class JoinedTemplate:
    """The joined template, readable the way the template's Path was read.

    About a hundred tests were written against the one template file as
    `TEMPLATE.read_text(encoding='utf-8')`. This stands in for that Path so
    they read the joined page, with the line that names it the only change."""

    def read_text(self, encoding: str = 'utf-8', errors: str | None = None) -> str:
        return read_template()

    def __repr__(self) -> str:
        return '<the dashboard template, joined from src/dashboard/>'


JOINED_TEMPLATE = JoinedTemplate()

#: The dashboard's script is kept as parts too (Stage 87 item 4): every part
#: whose name starts with this, in the order page.html includes them, joins
#: into the one script app.js was.
APP_PREFIX = 'app_'


def app_parts(directory: Path = DASHBOARD_DIR) -> list[Path]:
    """The script's parts, in page order."""
    shell = (directory / SHELL).read_text(encoding='utf-8')
    return [directory / name for name in includes(shell) if name.startswith(APP_PREFIX)]


def app_script(directory: Path = DASHBOARD_DIR) -> str:
    """The dashboard's whole script, joined from its parts: what app.js held."""
    return ''.join(p.read_text(encoding='utf-8') for p in app_parts(directory))


class AppScript:
    """The joined script, readable the way app.js's Path was read, for the
    tests written against `.../src/dashboard/app.js`."""

    def read_text(self, encoding: str = 'utf-8', errors: str | None = None) -> str:
        return app_script()

    def __repr__(self) -> str:
        return "<the dashboard's script, joined from src/dashboard/app_*.js>"


APP_SCRIPT = AppScript()

#: Files kept as parts that a check may still name by their old path.
JOINED_FILES: dict[str, Callable[[], str]] = {'src/dashboard/app.js': app_script}


def read_repo_file(rel: str) -> str:
    """A repository file's text by its path from the repository root. A file in
    JOINED_FILES reads as its joined parts, so a check that lists files by path
    keeps its names (Stage 87 item 4)."""
    if rel in JOINED_FILES:
        return JOINED_FILES[rel]()
    return (ROOT / rel).read_text(encoding='utf-8')


#: The stylesheets that are not part of the NFL template: the home page's and
#: the NHL's and NBA's. They load after the shared styles.css and use its
#: tokens, so the CSS guards read them too (Stage 78 item 36, the 2026-10-13
#: audit's X9: every motion, token and type-scale violation it found lived in
#: these three files, which no guard read).
SPORT_SHEETS = (
    ROOT / 'src' / 'site' / 'home' / 'home.css',
    ROOT / 'src' / 'sports' / 'nhl' / 'pages' / 'nhl.css',
    ROOT / 'src' / 'sports' / 'nba' / 'pages' / 'nba.css',
    ROOT / 'src' / 'sports' / 'ncaam' / 'pages' / 'march.css',
    ROOT / 'src' / 'sports' / 'mlb' / 'pages' / 'mlb.css',
    ROOT / 'src' / 'site' / 'ops' / 'ops.css',
)


def every_stylesheet() -> list[tuple[str, str]]:
    """(name, CSS) for the NFL template's <style> block and each sport sheet."""
    page = read_template()
    out = [('the NFL template', page[page.index('<style'):page.index('</style>')])]
    for path in SPORT_SHEETS:
        out.append((path.relative_to(ROOT).as_posix(), path.read_text(encoding='utf-8')))
    return out

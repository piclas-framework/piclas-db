# ==================================================================================================================================
# Copyright (c) 2026 Stephen Copplestone and the piclas-db contributors (see CONTRIBUTORS.md)
#
# This file is part of piclas-db (github.com/piclas-framework/piclas-db). piclas-db is free software: you can redistribute it and/or
# modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3
# of the License, or (at your option) any later version.
#
# piclas-db is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty
# of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License v3.0 for more details.
#
# You should have received a copy of the GNU General Public License along with piclas-db. If not, see <https://www.gnu.org/licenses/>.
# ==================================================================================================================================
"""The color scheme of piclas-db: what a color means is the same in every command, so that output can be read at a glance.

| Role | Color | Meaning |
| --- | --- | --- |
| ok | green, ✓ | done, valid, the same values |
| check | yellow, ! | to look at: a decision, a flagged row, a row's name in a comparison |
| error | red, ✗ | failed, not converted, differing values |
| command | cyan | a command to run next (copy it) |
| heading | bold | the subject of a block: a table, a paper |
| quiet | gray | details: file names, counts, borders, already done |
| alert | white on red | the two values that differ ('X vs. Y') in a comparison |
| value | bold yellow | what differs per case in instructions (database, species, link): what to select or type |

Colors only on a terminal, not with NO_COLOR; --color always/never or FORCE_COLOR decide otherwise (common/table.py)."""

from collections.abc import Callable

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.common.table import paint, use_color
# ==================================================================================================================================

ROLES = {'ok': 'green', 'check': 'yellow', 'error': 'red', 'command': 'cyan', 'heading': 'bold', 'quiet': 'dim', 'alert': 'alert', 'value': 'value'}
MARKS = {'ok': '✓', 'check': '!', 'error': '✗'}


def styled(text: str, role: str) -> str:
    """Text in the color of its role (plain without colors)"""
    return paint(text, ROLES[role], use_color())


def command_line(command: str, comment: str = '', indent: int = 4) -> str:
    """A command on a line of its own in the command color, with a shell comment in gray behind it: what running it does"""
    return ' ' * indent + styled(command, 'command') + (styled(f'   # {comment}', 'quiet') if comment else '')


def marked(text: str, role: str) -> str:
    """A line with the mark and color of its role: '✓ 34 rows converted', '! M taken as molecules', '✗ row 15F not converted'"""
    return styled(f'{MARKS[role]} {text}', role)


def rule(title: str, width: int, heavy: bool = False, indent: int = 0) -> str:
    """A section line across the terminal with its title: '══ /Cross-Sections ═════' (heavy: a group of the file),
    '── Ar-electron ──────' (light: a part of it)"""
    char = '═' if heavy else '─'
    left = ' ' * indent + char * 2 + ' '
    rest = max(width - len(left) - len(title) - 1, 3)
    return styled(left, 'quiet') + styled(title, 'heading') + styled(' ' + char * rest, 'quiet')


def fit(head: str, segments: list[tuple[str, str]], indent: int, width: int, paint: Callable[[str, str], str], narrow: int = 70) -> list[str]:
    """A dataset row on as few lines as the terminal allows: the head (already colored, `indent` visible characters wide), then
    the segments (text, role) on the same line as long as they fit, otherwise on the next line at the same column; a segment longer
    than a line is wrapped at its blanks"""
    import textwrap  # noqa: PLC0415

    if width - indent < narrow:  # a narrow terminal: the segments below the row, further left
        lines, indent = [head, ''], 8
        lines[-1] = ' ' * indent
    else:
        lines = [head + '   ']  # the head is `indent - 3` characters wide
    used = indent
    room = max(width - indent, 40)
    for text, role in segments:
        if used > indent and used + 3 + len(text) > width:
            lines.append(' ' * indent)
            used = indent
        if not segments:
            break
        pieces = textwrap.wrap(text, room - 2, subsequent_indent='  ', break_on_hyphens=False) or ['']
        for index, piece in enumerate(pieces):
            if index:
                lines.append(' ' * indent)
                used = indent
            separator = '   ' if used > indent else ''
            lines[-1] += separator + paint(piece, role)
            used += len(separator) + len(piece)
    return [line.rstrip() for line in lines if line.strip()]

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


def marked(text: str, role: str) -> str:
    """A line with the mark and color of its role: '✓ 34 rows converted', '! M taken as molecules', '✗ row 15F not converted'"""
    return styled(f'{MARKS[role]} {text}', role)

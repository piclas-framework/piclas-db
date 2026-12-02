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
"""Progress bar with spinner (import --literature) and the color modes (--color, NO_COLOR, FORCE_COLOR)"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import time

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import pytest

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.common import table
from piclas_db.common.spinner import Progress
# ==================================================================================================================================


def test_progress_bar(capsys: pytest.CaptureFixture[str]) -> None:
    progress = Progress(4, enabled=True)
    assert progress.line(1, '⠋', 'paper.pdf').startswith('⠋ [█████░░░░░░░░░░░░░░░] 1/4  25% paper.pdf')
    with progress.step(2, 'slow.pdf'):
        time.sleep(0.25)
    err = capsys.readouterr().err
    assert '2/4  50% slow.pdf' in err and err.endswith('\r\033[K')  # drawn while running, cleared afterwards
    with Progress(4, enabled=False).step(0, 'quiet.pdf'):  # not a terminal: nothing at all
        pass
    assert capsys.readouterr().err == ''


def test_color_modes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(table, 'interactive', lambda: False)
    monkeypatch.delenv('NO_COLOR', raising=False)
    monkeypatch.delenv('FORCE_COLOR', raising=False)
    monkeypatch.delenv('CLICOLOR_FORCE', raising=False)
    monkeypatch.setitem(table.COLOR_MODE, 'mode', 'auto')
    assert not table.use_color()  # a pipe
    monkeypatch.setenv('FORCE_COLOR', '1')
    assert table.use_color()
    monkeypatch.setenv('NO_COLOR', '1')
    assert not table.use_color()  # NO_COLOR wins over FORCE_COLOR
    monkeypatch.setitem(table.COLOR_MODE, 'mode', 'always')
    assert table.use_color()  # the command line wins over both
    monkeypatch.setitem(table.COLOR_MODE, 'mode', 'never')
    monkeypatch.delenv('NO_COLOR')
    assert not table.use_color()


def test_table_with_empty_column() -> None:
    """A column without any text (no header, empty cells) must not break the layout (it crashed in a narrow terminal)"""
    lines = table.render(['#', '', 'File'], [table.Row(['1', '', 'Park 1990 - Nonequilibrium Hypersonic Aerothermodynamics.djvu'])], width=40)
    assert lines and all(len(line) <= 40 for line in lines)


def test_marked_parts() -> None:
    """Only the parts matching the pattern get the background; the rest keeps its color; without colors the text is unchanged"""
    text = 'C 2.1e-14 vs. 1.001e-16 (209.7x); n -0.560 vs. +0.000'
    assert table.paint_marked(text, 'red', table.HIGHLIGHT, False) == text
    painted = table.paint_marked(text, 'red', table.HIGHLIGHT, True)
    assert painted.count('\x1b[97;41m') == 2 and '\x1b[97;41m2.1e-14 vs. 1.001e-16\x1b[0m' in painted and '\x1b[31m (209.7x); n \x1b[0m' in painted


def test_progress_with_time(capsys: pytest.CaptureFixture[str]) -> None:
    """The bar with elapsed time and the time left (OCR of a scan, many cells)"""
    from piclas_db.common.spinner import elapsed_text  # noqa: PLC0415
    from piclas_db.commands.extract import page_text  # noqa: PLC0415

    progress = Progress(10, enabled=True)
    progress.show(4, 'OCR of the cells', time.monotonic() - 8.0)
    err = capsys.readouterr().err
    assert '4/10' in err and '8 s elapsed, about 12 s left' in err and 'OCR of the cells' in err
    Progress(10, enabled=False).show(4, 'quiet', time.monotonic())
    assert capsys.readouterr().err == ''
    assert (elapsed_text(42), elapsed_text(185)) == ('42 s', '3:05 min')
    assert (page_text([6, 7]), page_text([3, 5]), page_text([9])) == ('6-7', '3,5', '9')


def test_guide_lxcat() -> None:
    """The LXCat guide: species as LXCat lists them (CO2, not co2), the projectile step, the varying parts highlighted"""
    from piclas_db.guide import formula, guide  # noqa: PLC0415
    from piclas_db.resolve import Requirement  # noqa: PLC0415

    assert [formula(name) for name in ('co2', 'h2', 'ar', 'xe', 'n2')] == ['CO2', 'H2', 'Ar', 'Xe', 'N2']
    text = '\n'.join(guide(Requirement('lxcat', 'phelps/co2')))
    assert 'first e (electron scattering' in text and 'then the target CO2' in text and 'select: Phelps' in text
    table.COLOR_MODE['mode'] = 'always'
    try:
        assert '\x1b[1;33mCO2\x1b[0m' in '\n'.join(guide(Requirement('lxcat', 'phelps/co2')))
    finally:
        table.COLOR_MODE['mode'] = 'auto'

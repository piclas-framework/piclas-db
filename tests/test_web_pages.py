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
# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
"""Species values from saved web pages (CCCBDB, NIST-JANAF): synthetic pages in their layout, invented values"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import pathlib
from collections.abc import Sequence

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import pytest

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.extract.web_pages import degeneracy, fill_rows, piclas_name, rows_of
# ==================================================================================================================================


def page(path: pathlib.Path, pages: Sequence[Sequence[tuple[float, float, str]]]) -> None:
    """A PDF with words at (x, y) in pt from the top left (text that pdfplumber reads: TrueType fonts)"""
    import matplotlib  # noqa: PLC0415

    matplotlib.use('Agg')
    matplotlib.rcParams['pdf.fonttype'] = 42
    from matplotlib.backends.backend_pdf import PdfPages  # noqa: PLC0415
    from matplotlib.figure import Figure  # noqa: PLC0415

    with PdfPages(path) as pdf:
        for words in pages:
            figure = Figure(figsize=(842 / 72, 595 / 72))
            for x, y, text in words:
                figure.text(x / 842, 1 - y / 595, text, fontsize=9, va='top')
            pdf.savefig(figure)


def test_names_and_lines() -> None:
    assert piclas_name('CH2') == 'CH2' and piclas_name('H3+') == 'H3Ion1' and piclas_name('Fe1+(g)') == 'FeIon1' and piclas_name('C1O2(g)') == 'CO2'
    assert degeneracy('E') == 2 and degeneracy('T2') == 3 and degeneracy('Πu') == 2 and degeneracy('A1') == 1 and degeneracy('Σg+') == 1
    words = [  # CH₂ and A₁ as on a CCCBDB page: the subscript a word of its own, 4 pt lower, touching the word before
        {'text': 'CH', 'x0': 38.0, 'x1': 55.0, 'top': 246.0, 'bottom': 258.0},
        {'text': '2', 'x0': 55.0, 'x1': 60.0, 'top': 250.0, 'bottom': 258.0},
        {'text': '73.05', 'x0': 136.0, 'x1': 160.0, 'top': 247.0, 'bottom': 258.0},
        {'text': 'next', 'x0': 38.0, 'x1': 60.0, 'top': 267.0, 'bottom': 279.0},
    ]
    assert [[token.text for token in line] for line in rows_of(words)] == [['CH2', '73.05'], ['next']]


def test_fill_from_pages(tmp_path: pathlib.Path) -> None:
    pytest.importorskip('pdfplumber')
    pdf = tmp_path / 'pages.pdf'
    vibrations = [
        (34, 150, 'Listing of experimental vibrational data for CH4 (Methane)'),
        (176, 255, 'Fundamental'),
        (249, 255, 'Harmonic'),
        (324, 255, 'Reference'),
        (73, 276, '1'),
        (138, 276, 'A1'),
        (211, 276, '2900.0'),
        (324, 276, 'X'),
        (73, 298, '2'),
        (138, 298, 'E'),
        (211, 298, '1500.0'),
        (324, 298, 'X'),
        (73, 320, '3'),
        (138, 320, 'T2'),
        (73, 342, '4'),
        (138, 342, 'T2'),
        (211, 342, '1300.0'),
        (211, 320, '3000.0'),
        (260, 320, '3100'),
        (324, 320, 'X'),
        (34, 360, 'References'),
    ]
    rotations = [
        (34, 150, 'Experimental rotational constants'),
        (38, 228, 'Species'),
        (91, 228, 'Name'),
        (154, 228, 'A'),
        (204, 228, 'B'),
        (250, 228, 'C'),
        (310, 228, 'squib'),
        (38, 247, 'CH4'),
        (80, 247, 'Methane'),
        (186, 247, '5.2000'),
        (278, 247, '1999Aaa/Bbb:1'),  # a spherical top: only B printed
        (34, 300, 'References'),
    ]
    janaf = [
        (34, 40, 'Iron, Ion (Fe+)   Fe1+(g)'),
        (34, 60, 'T(K) Cp S -[G-H(Tr)]/T H-H(Tr) delta-f H delta-f G log Kf'),
        (34, 80, '0 0. 0. INFINITE -6.900 1170.000'),
        (34, 100, '298.15 26.0 181.0 181.0 0. 1180.000 1130.000 -197.0'),
    ]
    page(pdf, [vibrations, rotations, janaf])
    rows, notes = fill_rows(pdf, ['vib_modes', 'rot_constants'])
    assert rows == [['CH4 p.1/2', 'CH4', '2900.0 1500.0x2 3000.0x3 1300.0x3', '5.2000x3']]  # the harmonic 3100 is not a fundamental; B of a spherical top x3
    assert any('degenerate modes' in note for note in notes)
    rows, notes = fill_rows(pdf, ['dfH_298', 'dfH_298_electron'])
    assert rows == [['Fe1+(g) p.3', 'FeIon1', '', '1180.000']]

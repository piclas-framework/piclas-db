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
"""NIST CCCBDB pages of experimental data: a synthetic page in the layout of exp2x.asp (invented values), identification, store,
explain and build"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import pathlib
import urllib.request
from typing import Self

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import numpy as np
import pytest

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.sources import cccbdb
from piclas_db.sources.identify import identify
# ==================================================================================================================================


def page(formula: str = 'CH<sub>4</sub>', name: str = 'Methane', modes: str = '', rotations: str = '') -> str:
    """A page in the structure of https://cccbdb.nist.gov/exp2x.asp (invented values)"""
    return f"""<html><head><title>CCCBDB listing of experimental data page 2</title></head><body>
<h1>Experimental data for {formula} <span class="nowrap">({name})</span></h1>
<table class="border"><tr><th>State</th><th>Conformation</th></tr><tr><td><sup>1</sup>A<sub>1</sub></td><td>TD</td></tr></table>
<div class="box" title="Enthalpy and Entropy and more"><table Border="1"><tr><th>Property</th><th>Value</th></tr>
<tr><td>Hfg(298.15K) <img src="x.gif"></td><td class="num">-70.00</td><td>0.4</td></tr></table></div>
<div class="box" title="Vibrational symmetries, frequencies, and intensities"><table class="border">
<tr><th rowspan=2>Mode Number</th><th rowspan=2>Symmetry</th><th colspan=3>Frequency</th></tr>
<tr><th>Fundamental</th><th>Harmonic</th><th>Reference</th></tr>{modes}</table></div>
<div class="box" title="Rotational Constants"><table BORDER="1"><tr><th>A</th><th>B</th><th>C</th><th>reference</th><th>comment</th></tr>
{rotations}</table></div>
<hr><div class="box" title="References"><table border="1" id="reftable"><tr><th>squib</th><th>reference</th><th>DOI</th></tr>
<tr><td class="ref" id="1999Aaa"><a NAME="1999Aaa">1999Aaa</a></td><td>A. Author, J. Invented 1, 1 (1999)</td><td>10.0/x</td></tr></table></div>
</body></html>"""


MODES = ''.join(
    f'<tr><td>{number}</td><td class="sym">{symmetry}</td><td class="num">{value}</td><td class="num">&nbsp;</td><td class="ref"><a>1999Aaa</a></td></tr>'
    for number, symmetry, value in [(1, 'A<sub>1</sub>', 2900), (2, 'E', 1500), (3, 'T<sub>2</sub>', 3000), (4, 'T<sub>2</sub>', 1300)]
)
ROTATION = '<TR><TD></TD><TD>5.2</TD><TD></TD><td class="ref"><a>1999Aaa</a></td><TD></TD>'  # a spherical top: only B, no </TR>


def test_parse_and_values() -> None:
    parsed = cccbdb.parse_cccbdb(page(modes=MODES, rotations=ROTATION))
    assert parsed.formula == 'CH4' and parsed.name == 'Methane' and parsed.state == '1A1' and parsed.heat_298 == '-70.00'
    assert parsed.references == {'1999Aaa': 'A. Author, J. Invented 1, 1 (1999) (DOI 10.0/x)'}
    assert cccbdb.species_values(parsed) == ({'vib_modes': '2900 1500x2 3000x3 1300x3', 'rot_constants': '5.2x3', 'symmetry_number': '12', 'linear': '0'}, [])
    empty = cccbdb.parse_cccbdb(page('H<sub>3</sub><sup>+</sup>', 'hydrogen trimer cation'))  # H3+: the tables without rows
    assert empty.species == 'H3Ion1' and cccbdb.species_values(empty)[0] == {'symmetry_number': '12', 'linear': '0'} and len(cccbdb.species_values(empty)[1]) == 2  # the fixture's point group


def test_download_store_explain_build(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from piclas_db.model import Database, Species  # noqa: PLC0415
    from piclas_db.piclas_db import main  # noqa: PLC0415
    from piclas_db.readers import read_database  # noqa: PLC0415
    from piclas_db.schema import Schema  # noqa: PLC0415
    from piclas_db.writer import write_database  # noqa: PLC0415

    monkeypatch.setenv('PICLAS_DB_STORE', str(tmp_path / 'store'))
    asked = []

    class Response:
        def __init__(self, text: str) -> None:
            self.text = text

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            pass

        def read(self) -> bytes:
            return self.text.encode()

    def urlopen(request: urllib.request.Request, timeout: float) -> Response:
        asked.append(request.full_url)
        return Response(page(modes=MODES, rotations=ROTATION))

    monkeypatch.setattr(cccbdb.urllib.request, 'urlopen', urlopen)
    monkeypatch.setattr(cccbdb, 'PAUSE', 0.0)
    assert main(['fetch', '--need', 'cccbdb/ch4']) == 0
    assert asked == ['https://cccbdb.nist.gov/exp2x.asp?casno=74828&charge=0']
    assert main(['fetch', '--need', 'cccbdb/h3ion1']) == 1  # the page is for CH4, not H3+: refused
    assert asked[-1].endswith('casno=28132481&charge=1')

    old = tmp_path / 'old.h5'
    database = Database(path=str(old), schema=Schema.SPECIES_DATABASE)
    database.species = {'CH4': Species(name='CH4', attributes={'CharaTempVib': [2900 * 1.438777] + [1500 * 1.438777] * 2 + [3000 * 1.438777] * 3 + [1300 * 1.438777] * 3, 'CharaTempRot': [7.6] * 3})}
    write_database(database, old)
    capsys.readouterr()
    assert main(['rebuild', str(old), '--explain', '--section', 'species', '--color', 'never']) == 0
    out = capsys.readouterr().out
    assert 'cccbdb' in out and 'experimental' in out and '✗ 7.482×3' in out  # 5.2 cm⁻¹ x hc/k against the file's 7.6 K

    recipe = tmp_path / 'recipe.yaml'
    recipe.write_text('species_parameters:\n  - source: cccbdb/ch4\nspecies:\n  CH4: {}\n')
    assert main(['build', str(recipe), '-o', str(tmp_path / 'new.h5'), '--offline']) == 0  # a database page: no review needed
    built = read_database(tmp_path / 'new.h5').species['CH4']
    assert np.asarray(built.attributes['CharaTempVib']).size == 9 and 'NIST Computational Chemistry' in str(built.provenance.reference)


def test_identify(tmp_path: pathlib.Path) -> None:
    path = tmp_path / 'saved.html'
    path.write_text(page(modes=MODES, rotations=ROTATION))
    found = identify(path)
    assert found.provider == 'cccbdb' and found.dataset == 'ch4' and found.species == ['CH4']


def test_point_group_symmetry_number_and_linear() -> None:
    expected = {
        'TD': (12, False),
        'Td': (12, False),
        'D3H': (6, False),
        'C2V': (2, False),
        'C3V': (3, False),
        'DINFH': (2, True),
        'D∞h': (2, True),
        'C*V': (1, True),
        'CS': (1, False),
        'OH': (24, False),
        'D2D': (4, False),
        'S4': (2, False),
    }
    for group, (sigma, linear) in expected.items():
        assert (cccbdb.symmetry_number(group), cccbdb.is_linear(group)) == (sigma, linear), group
    assert cccbdb.symmetry_number('XYZ') is None and cccbdb.symmetry_number('C2D') is None and cccbdb.is_linear('') is None
    parsed = cccbdb.parse_cccbdb(page(modes=MODES, rotations=ROTATION))
    assert parsed.point_group == 'TD'
    cells, notes = cccbdb.species_values(parsed)
    assert (cells['symmetry_number'], cells['linear'], notes) == ('12', '0', [])
    from piclas_db.species_tables import convert  # noqa: PLC0415

    assert convert('symmetry_number', 12.0) == {'SymmetryFactor': 12} and isinstance(convert('linear', 1.0)['LinearMolec'], int)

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
"""NIST-JANAF tables as tab-delimited text (first rows of Fe-008 and Fe-009 as published), identification, download, explain, build"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import pathlib

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import pytest

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.sources import janaf
from piclas_db.sources.identify import IdentifyError, identify
# ==================================================================================================================================

HEADER = 'T(K)\tCp\tS\t-[G-H(Tr)]/T\tH-H(Tr)\tdelta-f H\tdelta-f G\tlog Kf\n'
FE = 'Iron (Fe)\tFe1(g)\n' + HEADER + '0\t0.\t0.\tINFINITE\t-6.850\t413.127\t413.127\tINFINITE\n298.15\t25.675\t180.488\t180.488\t0.\t415.471\t369.804\t-64.788\n'
FE_ION = 'Iron, Ion (Fe+)\tFe1+(g)\n' + HEADER + '0\t0.\t0.\tINFINITE\t-6.936\t1172.517\n298.15\t26.068\t181.857\t181.857\t0.\t1181.144\t1128.814\t-197.764\n'


def test_parse_identify(tmp_path: pathlib.Path) -> None:
    table = janaf.parse_janaf(FE_ION)
    assert table.species == 'FeIon1' and table.heat_298 == '1181.144' and table.column == 'dfH_298_electron'
    assert janaf.table_of('fe-008') == 'Fe-008' and janaf.table_of('feion1') == 'Fe-009'
    path = tmp_path / 'Fe-008.txt'
    path.write_text(FE)
    found = identify(path)
    assert found.provider == 'nist-janaf' and found.dataset == 'fe-008' and found.species == ['Fe']
    unnamed = tmp_path / 'table.txt'
    unnamed.write_text(FE)
    with pytest.raises(IdentifyError, match='name the file'):
        identify(unnamed)


def test_download_explain_build(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from piclas_db.model import Database, Species  # noqa: PLC0415
    from piclas_db.piclas_db import main  # noqa: PLC0415
    from piclas_db.readers import read_database  # noqa: PLC0415
    from piclas_db.schema import Schema  # noqa: PLC0415
    from piclas_db.writer import write_database  # noqa: PLC0415

    monkeypatch.setenv('PICLAS_DB_STORE', str(tmp_path / 'store'))
    monkeypatch.setattr(janaf, 'PAUSE', 0.0)
    monkeypatch.setattr(janaf, 'download', lambda dataset: (f'janaf-{dataset}.txt', FE if dataset == 'fe-008' else FE_ION))
    assert main(['fetch', '--need', 'nist-janaf/fe-008', 'nist-janaf/fe-009']) == 0

    old = tmp_path / 'old.h5'
    database = Database(path=str(old), schema=Schema.SPECIES_DATABASE)
    database.species = {'Fe': Species(name='Fe', attributes={'HeatOfFormation_K': 49969.87}), 'FeIon1': Species(name='FeIon1', attributes={})}
    write_database(database, old)
    capsys.readouterr()
    assert main(['rebuild', str(old), '--explain', '--section', 'species', '--color', 'never']) == 0
    out = capsys.readouterr().out
    assert 'nist-janaf' in out and 'HeatOfFormation_K' in out and '✓' in out  # 415.471 kJ/mol / R = 49969.7 K

    recipe = tmp_path / 'recipe.yaml'
    recipe.write_text('species_parameters:\n  - source: nist-janaf/fe-008\n  - source: nist-janaf/fe-009\nspecies:\n  Fe: {}\n  FeIon1: {}\n')
    assert main(['build', str(recipe), '-o', str(tmp_path / 'new.h5'), '--offline']) == 0
    species = read_database(tmp_path / 'new.h5').species
    assert species['Fe'].attributes['HeatOfFormation_K'] == pytest.approx(415.471 / 8.314462618e-3)
    assert species['FeIon1'].attributes['HeatOfFormation_K'] == pytest.approx(1181.144 / 8.314462618e-3 - 2.5 * 298.15)  # ion convention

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
import pathlib

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import pytest
import yaml

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.model import Database, Species
from piclas_db.piclas_db import main
from piclas_db.readers import read_database
from piclas_db.schema import Schema
from piclas_db.species_tables import SpeciesTableError, factor, read_species_table
from piclas_db.writer import write_database
from tests.test_literature import PDF
# ==================================================================================================================================
# A table in the style of Bird 1994, Table A2 (VHS diameters at 273 K), with invented values


def test_read_and_units() -> None:
    rows = read_species_table('# comment\nrow,species,dref\nN2,N2,4.17\nO2,O2,\n')
    assert rows[0].values == {'dref': 4.17} and rows[1].values == {}
    assert factor('dref', '1e-10 m') == pytest.approx(1.0e-10) and factor('dref', 'A') == pytest.approx(1.0e-10) and factor('omega', None) == pytest.approx(1.0)
    from piclas_db.species_tables import si_values  # noqa: PLC0415

    vi = read_species_table('row,species,viscosity_index\nN2,N2,0.74\n')[0]
    assert si_values({'columns': {}, 'constants': {'Tref': 273}}, vi) == pytest.approx({'Tref': 273.0, 'omega': 0.24})  # Bird's index - 0.5
    bird_1987 = read_species_table('row,species,dref\nN2,N2,4.07\n')[0]  # the index for every row, from the text: a constant
    assert si_values({'columns': {'dref': {'unit': '1e-10 m'}}, 'constants': {'Tref': 288, 'viscosity_index': 0.7}}, bird_1987) == pytest.approx({'Tref': 288.0, 'omega': 0.2, 'dref': 4.07e-10})
    with pytest.raises(SpeciesTableError):
        read_species_table('row,species,diameter\nN2,N2,4.17\n')


def test_template_add_explain_build(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    store = tmp_path / 'store'
    monkeypatch.setenv('PICLAS_DB_STORE', str(store))
    (tmp_path / 'book.pdf').write_bytes(PDF)
    assert main(['import', str(tmp_path / 'book.pdf'), '--literature', 'bird-1994', '--doi', '10.1093/oso/9780198561958.001.0001', '--no-lookup']) == 0
    work = tmp_path / 'work'
    assert main(['literature', 'template', 'bird-1994', 'tablea2-vhs', '--species-parameters', 'dref', '--constant', 'Tref=273', '--page', '430 (409)', '--table', 'A2', '-o', str(work)]) == 0
    record = yaml.safe_load((work / 'tablea2-vhs.extraction.yaml').read_text())
    assert record['species_table'] and record['columns']['dref']['unit'] == '1e-10 m' and record['constants'] == {'Tref': 273.0}
    (work / 'tablea2-vhs.csv').write_text((work / 'tablea2-vhs.csv').read_text() + 'N2,N2,4.17\nO2,O2,4.07\nAr,Ar,4.17\n')
    second = tmp_path / 'second'
    assert main(['literature', 'template', 'bird-1994', 'tablea2-vhs', '--species-parameters', 'dref', '--constant', 'Tref=273', '-o', str(second)]) == 0
    (second / 'tablea2-vhs.csv').write_text((second / 'tablea2-vhs.csv').read_text() + 'N2,N2,4.17\nO2,O2,4.70\nAr,Ar,4.17\n')  # a typo
    capsys.readouterr()
    assert main(['literature', 'compare', str(work / 'tablea2-vhs.extraction.yaml'), str(second / 'tablea2-vhs.extraction.yaml')]) == 1
    assert 'O2 dref: 4.07 vs. 4.7' in capsys.readouterr().out
    assert main(['literature', 'add', '-n', str(work / 'tablea2-vhs.extraction.yaml')]) == 0
    out = capsys.readouterr().out
    assert '│ Row' in out and '4.07e-10' in out  # a bordered table
    assert main(['literature', 'add', str(work / 'tablea2-vhs.extraction.yaml')]) == 0

    old = tmp_path / 'old.h5'
    database = Database(path=str(old), schema=Schema.SPECIES_DATABASE)
    database.species = {
        'N2': Species(name='N2', attributes={'dref': 4.17e-10, 'Tref': 273.0, 'omega': 0.74}),
        'O2': Species(name='O2', attributes={'dref': 3.96e-10, 'Tref': 273.0}),  # Bird 1987, not this table
    }
    write_database(database, old)
    capsys.readouterr()
    assert main(['rebuild', str(old), '--explain', '--color', 'never']) == 0
    out = capsys.readouterr().out
    assert '/Species' in out and '/Cross-Sections' in out
    rows = {line.split()[1]: line for line in out.splitlines() if line.startswith(('│ N2', '│ O2'))}
    assert '4.17' in rows['N2'] and '✓' in rows['N2'] and '3.96' in rows['O2'] and '✗ 4.07' in rows['O2']  # dref in 1e-10 m
    assert 'A2 = bird-1994 (tablea2-vhs)' in out and 'Legend' in out and '✗ 4.17 differs: the value of the table' in out and '2 species, 2 with values in species tables: 3 match, 1 differ' in out
    assert main(['rebuild', str(old), '--explain', '--section', 'species', '--color', 'never']) == 0
    out = capsys.readouterr().out
    assert '/Species' in out and '/Cross-Sections' not in out
    assert main(['rebuild', str(old), '--section', 'species']) == 1  # only with --explain

    recipe = tmp_path / 'recipe.yaml'
    recipe.write_text('species_parameters:\n  - source: literature/bird-1994/tablea2-vhs\n    attributes: [dref, Tref]\nspecies:\n  N2: {}\n  O2: {}\n')
    built = tmp_path / 'new.h5'
    assert main(['build', str(recipe), '-o', str(built), '--offline']) == 1  # pending review
    assert main(['build', str(recipe), '-o', str(built), '--offline', '--allow-unreviewed']) == 0
    species = read_database(built).species
    assert species['O2'].attributes['dref'] == pytest.approx(4.07e-10) and species['O2'].attributes['Tref'] == pytest.approx(273.0)
    assert 'dref, Tref:' in str(species['O2'].provenance.reference) and 'Table A2, row O2' in str(species['O2'].provenance.reference)


def test_other_tref() -> None:
    from piclas_db.species_tables import SpeciesCheck, other_tref, summary  # noqa: PLC0415

    checks = [
        SpeciesCheck('H2', 'Tref', 1000.0, 'differs', 'bird-1994/tablea2-vhs', 'H2', 273.0),
        SpeciesCheck('H2', 'dref', 2.68e-10, 'differs', 'bird-1994/tablea2-vhs', 'H2', 2.92e-10),  # not comparable
        SpeciesCheck('N2', 'Tref', 273.0, 'match', 'bird-1994/tablea2-vhs', 'N2', 273.0),
        SpeciesCheck('N2', 'dref', 4.07e-10, 'differs', 'bird-1994/tablea2-vhs', 'N2', 4.17e-10),  # a real difference
    ]
    assert [other_tref(check, checks) for check in checks] == [False, True, False, False]
    assert summary(checks, ['H2', 'N2']) == '2 species, 2 with values in species tables: 1 match, 2 differ, 1 at another Tref'

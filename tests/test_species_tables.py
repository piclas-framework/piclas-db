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
import numpy as np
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
    assert (
        'What is compared' in out
        and 'tablea2-vhs' in out
        and 'h5 [10⁻¹⁰ m]' in out
        and 'Legend' in out
        and '✗ 4.17 differs: the value of the table' in out
        and '2 species, 2 with values in species tables: 3 match, 1 differ' in out
    )
    assert main(['rebuild', str(old), '--explain', '--section', 'species', '--color', 'never']) == 0
    out = capsys.readouterr().out
    assert '/Species' in out and '/Cross-Sections' not in out
    assert main(['rebuild', str(old), '--section', 'species']) == 1  # only with --explain
    report = tmp_path / 'explain.md'
    assert main(['rebuild', str(old), '--explain', '--report', str(report), '--color', 'never']) == 0
    assert '## Species' in report.read_text() and 'tablea2-vhs' in report.read_text() and '\033[' not in report.read_text()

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


def test_molecular_constants_and_alpha() -> None:
    from piclas_db.species_tables import si_values  # noqa: PLC0415

    # Huber & Herzberg 1979, N2 X 1Σg+: ωe 2358.57 cm⁻¹, Be 1.99824 cm⁻¹, D0 9.759 eV (the file: 3393.3 K, 2.87 K, 9.759 eV)
    row = read_species_table('row,species,omega_e,B_e,D0\nX,N2,2358.57,1.99824,9.759\n')[0]
    record = {'columns': {'omega_e': {'unit': 'cm-1'}, 'B_e': {'unit': 'cm^-1'}, 'D0': {'unit': 'eV'}}, 'constants': {}}
    assert si_values(record, row) == pytest.approx({'CharaTempVib': 3393.47, 'CharaTempRot': 2.875, 'MomentOfInertia': 1.4007e-46, 'Ediss_eV': 9.759}, rel=1e-3)
    assert factor('D0', 'kJ/mol') == pytest.approx(1.0364e-2, rel=1e-4)
    vss = read_species_table('row,species,alpha\nN2,N2,1.36\n')[0]
    assert si_values({'columns': {}, 'constants': {}}, vss) == {'alphaVSS': 1.36}  # PICLas's name
    with pytest.raises(SpeciesTableError):
        factor('omega_e', 'K')


def test_rounded_and_molecular_columns() -> None:
    from piclas_db.species_tables import SpeciesCheck, compare, summary, terminal  # noqa: PLC0415

    assert compare(2.6, 2.618) == 'rounded' and compare(2.5, 2.728) == 'differs' and compare(24.0, 24.03) == 'rounded'
    assert compare(4.07e-10, 4.0712e-10) == 'match' and compare(6.26, 6.21) == 'differs'
    assert compare(4.0, 4.07) == 'differs' and compare(300.0, 288.0, 'Tref') == 'differs' and compare(0.2, 0.24) == 'differs'  # not rounding
    checks = [
        SpeciesCheck('O2', 'CharaTempVib', 2272.8, 'match', 'huber-1979/ground-states', 'O2 X', 2273.5),
        SpeciesCheck('O2', 'CharaTempRot', 2.1, 'rounded', 'huber-1979/ground-states', 'O2 X', 2.08),
        SpeciesCheck('O2', 'Ediss_eV', 5.115, 'match', 'huber-1979/ground-states', 'O2 X', 5.1156),
    ]
    import types  # noqa: PLC0415

    from piclas_db.species_tables import StoredTable  # noqa: PLC0415

    table = StoredTable(types.SimpleNamespace(meta={'dataset': 'literature/huber-1979/ground-states'}), {}, [])  # ty: ignore[invalid-argument-type]
    out = '\n'.join(terminal(checks, ['O2'], [table], 300))  # the attributes of molecular constants have units too (no KeyError)
    assert 'CharaTempVib' in out and 'h5 [K]' in out and 'h5 [eV]' in out and '≈ 2.08' in out
    assert summary(checks, ['O2']) == '1 species, 1 with values in species tables: 2 match, 1 rounded, 0 differ'


def test_polyatomic_and_heats() -> None:
    from piclas_db.species_tables import as_value, compare, formatted, si_values  # noqa: PLC0415

    # invented fundamentals and rotational constants in the style of CCCBDB (cm⁻¹), not the real values
    row = read_species_table('row,species,vib_modes,rot_constants\nCH4,CH4,2900 1500x2 3000*3 1300x3,5.2 5.2 5.2\n')[0]
    record = {'columns': {'vib_modes': {'unit': 'cm-1'}, 'rot_constants': {'unit': 'cm-1'}}, 'constants': {}}
    values = si_values(record, row)
    vib, moments = values['CharaTempVib'], values['MomentOfInertia']
    assert isinstance(vib, list) and isinstance(moments, list)
    assert len(vib) == 9 and vib[1] == pytest.approx(1500 * 1.438777) and moments[0] == pytest.approx(2.799275e-44 / 520.0)  # h/(8 pi^2 c B)
    stored = as_value(np.array([1500 * 1.438777, 2900 * 1.438777] + [1500 * 1.438777] + [3000 * 1.438777] * 3 + [1300 * 1.438777] * 3))
    assert stored is not None and compare(stored, vib) == 'match'  # another order: compared sorted
    assert compare([1.0, 2.0], [1.0, 2.0, 3.0]) == 'differs' and formatted([2206.0, 2206.0, 4342.0]) == '2206×2 4342' and formatted(49969.87) == '49970' and formatted(5.247e-47) == '5.247e-47'
    heats = read_species_table('row,species,dfH_298,dfH_298_electron\nFe,Fe,415.47,\nFe+,FeIon1,,1180.0\n')
    assert si_values({}, heats[0]) == pytest.approx({'HeatOfFormation_K': 415.47 / 8.314462618e-3})
    assert si_values({}, heats[1])['HeatOfFormation_K'] == pytest.approx(1180.0 / 8.314462618e-3 - 2.5 * 298.15)  # thermal electron -> ion convention
    with pytest.raises(SpeciesTableError):
        read_species_table('row,species,vib_modes\nCH4,CH4,2900 abc\n')


def test_rebuild_takes_matching_species_values(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """rebuild: the species values a stored table gives (✓, ≈) come from it (species_parameters of the derived recipe), the others
    are copied from the old file"""
    monkeypatch.setenv('PICLAS_DB_STORE', str(tmp_path / 'store'))
    (tmp_path / 'book.pdf').write_bytes(PDF)
    assert main(['import', str(tmp_path / 'book.pdf'), '--literature', 'bird-1994', '--doi', '10.1093/oso/9780198561958.001.0001', '--no-lookup']) == 0
    work = tmp_path / 'work'
    assert main(['literature', 'template', 'bird-1994', 'tablea2-vhs', '--species-parameters', 'dref', '--constant', 'Tref=273', '--page', '430', '--table', 'A2', '-o', str(work)]) == 0
    (work / 'tablea2-vhs.csv').write_text((work / 'tablea2-vhs.csv').read_text() + 'N2,N2,4.17\nO2,O2,4.07\n')
    assert main(['literature', 'add', str(work / 'tablea2-vhs.extraction.yaml')]) == 0
    old = tmp_path / 'old.h5'
    database = Database(path=str(old), schema=Schema.SPECIES_DATABASE)
    database.species = {
        'N2': Species(name='N2', attributes={'dref': 4.17e-10, 'Tref': 273.0, 'omega': 0.24}),
        'O2': Species(name='O2', attributes={'dref': 3.96e-10, 'Tref': 273.0}),  # not this table's diameter
    }
    write_database(database, old)
    capsys.readouterr()
    assert main(['rebuild', str(old), '-o', str(tmp_path / 'new.h5'), '--allow-unreviewed', '--offline']) == 0
    recipe = yaml.safe_load((tmp_path / 'new.recipe.yaml').read_text())
    assert {'source': 'literature/bird-1994/tablea2-vhs', 'attributes': ['dref', 'Tref'], 'species': ['N2']} in recipe['species_parameters']
    assert {'source': 'literature/bird-1994/tablea2-vhs', 'attributes': ['Tref'], 'species': ['O2']} in recipe['species_parameters']
    rebuilt = read_database(tmp_path / 'new.h5').species
    assert 'Table A2, row N2' in str(rebuilt['N2'].provenance.reference) and rebuilt['O2'].attributes['dref'] == pytest.approx(3.96e-10)  # copied

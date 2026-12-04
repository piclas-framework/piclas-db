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
import h5py
import numpy as np
import pytest

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.build import BuildError, build, piclas_name, products
from piclas_db.model import XSecKind
from piclas_db.piclas_db import main
from piclas_db.readers import read_database
from piclas_db.recipe import RecipeError, load_recipe
from piclas_db.reference import CM_TO_K
from piclas_db.resolve import resolve
from piclas_db.rules import Severity, run_checks
from piclas_db.store import Store
from tests.test_import import LXCAT, NIST_CSV
# ==================================================================================================================================
# Synthetic LXCat file with molecular processes (invented numbers, structure of an LXCat download)

MOLECULE = """LXCat, www.lxcat.net
Generated on 02 Jun 2026. All rights reserved.

RECOMMENDED REFERENCE FORMAT
- Test-M database, www.lxcat.net, retrieved on June 2, 2026.

xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
DATABASE:         Test-M database
PERMLINK:         www.lxcat.net/Test-M
xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
""" + ''.join(
    f"""
{keyword}
N2
 {param}
SPECIES: e / N2
PROCESS: {process}
PARAM.:  {parameters}
COLUMNS: Energy (eV) | Cross section (m2)
-----------------------------
 {start}\t0.0
 1.0e+2\t1.0e-20
-----------------------------
"""
    for keyword, param, process, parameters, start in (
        ('EFFECTIVE', '1.9e-5', 'E + N2 -> E + N2, Effective', 'm/M = 0.0000196', '0.0'),
        ('EXCITATION', '0.02', 'E + N2 -> E + N2(rot), Excitation', 'E = 0.02 eV', '0.02'),
        ('EXCITATION', '0.29', 'E + N2 -> E + N2(v=1), Excitation', 'E = 0.29 eV', '0.29'),
        ('EXCITATION', '6.17', 'E + N2 -> E + N2(A3), Excitation', 'E = 6.17 eV', '6.17'),
        ('IONIZATION', '15.6', 'E + N2 -> E + E + N2+, Ionization', 'E = 15.6 eV', '15.6'),
        ('IONIZATION', '24.3', 'E + N2 -> E + E + N + N+, Ionization', 'E = 24.3 eV', '24.3'),
        ('ATTACHMENT', '', 'E + N2 -> N2-, Attachment', '', '0.0'),
    )
)


@pytest.fixture
def store(tmp_path: pathlib.Path) -> Store:
    downloads = tmp_path / 'Downloads'
    downloads.mkdir()
    (downloads / 'argon.txt').write_text(LXCAT)
    (downloads / 'nitrogen.txt').write_text(MOLECULE)
    (downloads / 'Ar_I_levels.csv').write_text(NIST_CSV)
    assert main(['import', '--source-dir', str(downloads), '--store', str(tmp_path / 'store'), '--retrieved', '2026-11-17']) == 0
    return Store(tmp_path / 'store')


def write_recipe(tmp_path: pathlib.Path, text: str) -> pathlib.Path:
    path = tmp_path / 'recipe.yaml'
    path.write_text(text)
    return path


RECIPE = """
cross_sections:
  - source: lxcat/test-a+test-b/ar
    database: Test-A
    species: e / Ar
  - source: lxcat/test-a+test-b/ar
    species: Ar^+ / Ar
  - source: lxcat/test-m/n2
    species: e / N2
levels:
  - source: nist-asd/levels/ar
    species: Ar
species:
  Ar: {MassIC: 6.63e-26, InteractionID: 1}
  ArIon1: {MassIC: 6.6299e-26, ChargeIC: 1.602176634e-19, InteractionID: 10}
  electron: {MassIC: 9.1e-31, ChargeIC: -1.602176634e-19, InteractionID: 4}
reactions:
  'Ar+electron_ArIon1+electron+electron#1': {Reactants: [Ar, electron], Products: [ArIon1, electron, electron], ReactionModel: XSec, ChemistryModel: [[Ar_Ionization, '']]}
"""


def test_names() -> None:
    assert [piclas_name(name) for name in ('E', 'Ar+', 'Ar^+', 'Ar++', 'Ar^2+', 'Xe+2', 'N2+', 'Ar*', 'Ar(1S5)', 'Ar*(11.55eV)')] == [
        'electron',
        'ArIon1',
        'ArIon1',
        'ArIon2',
        'ArIon2',
        'XeIon2',
        'N2Ion1',
        'Ar',
        'Ar',
        'Ar',
    ]
    assert products('E + Ar -> E + E + Ar+, Ionization') == ['ArIon1', 'electron', 'electron']
    assert products('E + N2 -> E + E + N + N+, Ionization') == ['N', 'NIon1', 'electron', 'electron']


def test_build(store: Store, tmp_path: pathlib.Path) -> None:
    recipe = load_recipe(write_recipe(tmp_path, RECIPE))
    database, report = build(recipe, resolve(store, recipe.requirements))
    argon = database.collision_pairs['Ar-electron']
    assert [xsec.kind for xsec in argon.cross_sections] == [XSecKind.ELASTIC, XSecKind.REACTION]
    assert argon.cross_sections[1].key == 'ArIon1-electron-electron'
    assert argon.cross_sections[1].threshold == pytest.approx(15.7)
    assert argon.cross_sections[0].provenance.reference == 'Test-A database, www.lxcat.net, retrieved on June 1, 2026.'
    assert 'sha256' in str(argon.cross_sections[0].provenance.extra['* Source'])
    assert [xsec.kind for xsec in database.collision_pairs['Ar-ArIon1'].cross_sections] == [XSecKind.BACKSCATTER]

    nitrogen = {(xsec.group, xsec.key) for xsec in database.collision_pairs['N2-electron'].cross_sections}
    assert nitrogen == {
        (None, 'EFFECTIVE'),
        ('ROTATION', '0.02'),
        ('VIBRATION', '0.29'),
        ('ELECTRONIC', '6.17'),
        ('REACTION', 'N2Ion1-electron-electron'),
        ('REACTION', 'N-NIon1-electron-electron'),
    }
    assert any('ATTACHMENT not supported' in note for note in report.notes)

    levels = database.species['Ar'].electronic_levels
    assert levels is not None
    assert levels[1, 1] == pytest.approx(93000.0 * CM_TO_K)
    assert database.species['Ar'].attributes['MassIC'] == pytest.approx(6.63e-26)
    assert 'Ar+electron_ArIon1+electron+electron#1' in database.reactions


def test_build_command(store: Store, tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    recipe = write_recipe(tmp_path, RECIPE)
    output = tmp_path / 'database.h5'
    assert main(['build', str(recipe), '-o', str(output), '--store', str(store.root), '--offline']) == 0
    assert main(['build', str(recipe), '-o', str(output), '--store', str(store.root)]) == 1  # exists
    assert main(['build', str(recipe), '-o', str(output), '--store', str(store.root), '--force']) == 0
    database = read_database(output)
    assert database.summary()['cross-sections'] == 9
    errors = [finding for finding in run_checks(database) if finding.severity is Severity.ERROR]
    assert errors == []
    # the output is the same as the original data
    data = database.collision_pairs['Ar-electron'].of_kind(XSecKind.ELASTIC)[0].data
    assert np.array_equal(data, [[0.0, 1.0e-20], [10.0, 2.0e-20]])

    missing = write_recipe(tmp_path, 'cross_sections:\n  - source: lxcat/biagi-v7.1/xe\n    species: e / Xe\n')
    assert main(['build', str(missing), '-o', str(tmp_path / 'x.h5'), '--store', str(store.root)]) == 1
    assert 'missing' in capsys.readouterr().out


@pytest.mark.parametrize(
    ('text', 'message'),
    [
        ('cross_sections:\n  - species: e / Ar\n', 'source'),
        ('cross_sections:\n  - source: lxcat/x/y\n', 'species'),
        ('cross_sections:\n  - source: lxcat/x/y\n    species: e / Ar\n    types: {Isotropic: ELASTICC}\n', 'unknown kind'),
        ('levels:\n  - source: nist-asd/levels/ar\n', 'species'),
        ('species: [Ar]\n', 'mapping'),
        ('molecules: {}\n', 'unknown sections'),
        ('- a list\n', 'mapping'),
        (':\n  - [\n', 'cannot read'),
    ],
)
def test_recipe_errors(tmp_path: pathlib.Path, text: str, message: str) -> None:
    with pytest.raises(RecipeError, match=message):
        load_recipe(write_recipe(tmp_path, text))


def test_selection_errors(store: Store, tmp_path: pathlib.Path) -> None:
    for text, message in (
        ('cross_sections:\n  - source: lxcat/test-a+test-b/ar\n    species: e / Xe\n', 'no data'),
        ('cross_sections:\n  - source: lxcat/test-a+test-b/ar\n    database: Test-B\n    species: e / Ar\n', 'no data'),
    ):
        recipe = load_recipe(write_recipe(tmp_path, text))
        with pytest.raises(BuildError, match=message):
            build(recipe, resolve(store, recipe.requirements))
    selected = load_recipe(write_recipe(tmp_path, 'cross_sections:\n  - source: lxcat/test-m/n2\n    species: e / N2\n    processes: [Effective]\n    pair: N2-electron\n'))
    database, _ = build(selected, resolve(store, selected.requirements))
    assert len(database.collision_pairs['N2-electron'].cross_sections) == 1


def test_build_xsec_layout(store: Store, tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    recipe = write_recipe(tmp_path, RECIPE)
    output = tmp_path / 'xsec.h5'
    assert main(['build', str(recipe), '-o', str(output), '--store', str(store.root), '--offline', '--layout', 'xsec']) == 0
    assert 'not written in the xsec layout' in capsys.readouterr().out  # species and reactions of the recipe
    database = read_database(output)
    assert database.schema.name == 'LEGACY_XSEC' and database.summary()['cross-sections'] == 9
    with h5py.File(output, 'r') as h5:
        assert 'Ar-electron' in h5 and 'Cross-Sections' not in h5 and 'Species' not in h5  # pairs at the root (Particles-CollXSec-Database)
        assert h5.attrs['* piclas-db command'].endswith('--layout xsec')


def test_levels_with_the_ionization_limit_last(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """PICLas convention: bound levels, then the ionization limit with degeneracy 1 as last level; autoionizing levels left out;
    bracketed (theoretical) energies included by default, left out with estimated: false"""
    from tests.test_import import NIST_CSV_FORM  # noqa: PLC0415

    (tmp_path / 'NIST-Tx-I-CSV.csv').write_text(NIST_CSV_FORM)
    assert main(['import', str(tmp_path / 'NIST-Tx-I-CSV.csv'), '--store', str(tmp_path / 'store'), '--retrieved', '2026-11-19']) == 0
    for estimated, degeneracies in ((False, [1.0, 5.0, 3.0, 1.0]), (True, [1.0, 5.0, 3.0, 7.0, 1.0])):
        recipe = write_recipe(tmp_path, 'levels:\n  - source: nist-asd/levels/tx\n    species: Tx\n' + ('' if estimated else '    estimated: false\n'))
        output = tmp_path / f'db-{estimated}.h5'
        capsys.readouterr()
        assert main(['build', str(recipe), '-o', str(output), '--store', str(tmp_path / 'store'), '--offline']) == 0
        out = capsys.readouterr().out
        levels = read_database(output).species['Tx'].electronic_levels
        assert levels is not None and levels[:, 0].tolist() == degeneracies
        assert levels[-1, 1] == pytest.approx(100000.0 * CM_TO_K)
        assert '1 levels at or above the ionization limit (100000 cm-1) left out' in out and 'the last one the ionization limit' in out
        assert ('1 levels with energies in brackets (theoretical or derived) left out' in out) is not estimated
        assert ('1 levels with energies in brackets (theoretical or derived values in NIST ASD) included' in out) is estimated
        assert not [finding for finding in run_checks(read_database(output)) if finding.rule.startswith('levels-')]


def test_mostly_theoretical_levels_warning(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """He I or H-like ions: NIST ASD gives theoretical values for most levels; leaving them out (estimated: false) is a warning"""
    from tests.test_import import NIST_CSV_FORM  # noqa: PLC0415

    text = NIST_CSV_FORM.replace('"=""""","=""90000.0000"""', '"=""[""","=""90000.0000"""').replace('"=""""","=""91000.0000"""', '"=""[""","=""91000.0000"""')
    (tmp_path / 'NIST-Tx-I-CSV.csv').write_text(text)
    assert main(['import', str(tmp_path / 'NIST-Tx-I-CSV.csv'), '--store', str(tmp_path / 'store'), '--retrieved', '2026-11-19']) == 0
    recipe = write_recipe(tmp_path, 'levels:\n  - source: nist-asd/levels/tx\n    species: Tx\n    estimated: false\n')
    capsys.readouterr()
    assert main(['build', str(recipe), '-o', str(tmp_path / 'db.h5'), '--store', str(tmp_path / 'store'), '--offline']) == 0
    out = capsys.readouterr().out
    assert 'WARNING Tx (nist-asd/levels/tx/' in out and '3 of 4 bound levels are theoretical; without them 1 remain' in out


def test_products_and_unnamed_cross_sections() -> None:
    """Products from the reaction text of TXT and XML downloads; a process without a dataset name is skipped, not written"""
    from piclas_db.build import products  # noqa: PLC0415

    assert products('E + He -> E + E + He^+, Ionization') == ['HeIon1', 'electron', 'electron']
    assert products('e + He → e + e + He^+, Ionization') == ['HeIon1', 'electron', 'electron']
    assert products('E + CO2, Attachment') == []


def test_excitation_kinds_and_ionization_without_products() -> None:
    """Excited states as Phelps and Biagi write them (LXCat process texts of 2026-12), 'E + Xe, Ionization'"""
    from piclas_db.build import BuildReport, classify, excitation_evidence  # noqa: PLC0415
    from piclas_db.model import XSecKind  # noqa: PLC0415
    from piclas_db.recipe import CrossSectionSelection  # noqa: PLC0415
    from piclas_db.resolve import Requirement  # noqa: PLC0415
    from piclas_db.sources.lxcat import LXCatProcess  # noqa: PLC0415

    def process(text: str, kind: str = 'EXCITATION', comments: tuple[str, ...] = (), species: str = 'e / N2') -> LXCatProcess:
        return LXCatProcess(database='Phelps', type=kind, species=species, process=text, parameters='E = 0.29 eV, complete set', comments=list(comments))

    vib, elec, rot = XSecKind.VIBRATION, XSecKind.ELECTRONIC, XSecKind.ROTATION
    cases = {
        'E + N2 -> E + N2(v1), Excitation': (vib, True),
        'E + N2 -> E + N2(v1res), Excitation': (vib, True),
        'E + N2 -> E + N2(rot), Excitation': (rot, True),
        'E + N2 -> E + N2(A3,v0-4), Excitation': (elec, True),  # an electronic state with a vibrational range
        "E + N2 -> E + N2(B'3), Excitation": (elec, True),
        "E + N2 -> E + N2(a''1), Excitation": (elec, True),
        'E + N2 -> E + N2(SUM), Excitation': (elec, True),
        'E + CO2 -> E + CO2(0.083eV), Excitation': (vib, True),  # Phelps: vibrational levels without asterisk
        'E + CO2 -> E + CO2*(7.0eV), Excitation': (elec, True),
        'E + Ar -> E + Ar*(11.55eV), Excitation': (elec, True),
        'E + CO2, Excitation': (elec, False),  # 3.85 eV: the text does not say it
        'E + H2 -> E + H2(j0-2)(0.044eV), Excitation': (rot, True),  # Phelps H2: state, then energy
        'E + H2 -> E + H2(V1)(0.516eV), Excitation': (vib, True),
        'E + H2 -> E + H2(B3SIG)(8.9eV), Excitation': (elec, True),
        'E + H2 -> E + H2(C1PI)(12.4eV), Excitation': (elec, True),
        'E + H2 -> E + H(n=2)(15.0eV), Excitation': (elec, True),
        'E + H2 -> E + H2(RYDBERG_SUM)(15.2eV), Excitation': (elec, True),
    }
    for text, expected in cases.items():
        assert excitation_evidence(process(text)) == expected, text
    assert excitation_evidence(process('E + CO2 -> E + CO2(0.339eV), Excitation', comments=('Vibrational Excitation.',))) == (vib, True)
    report = BuildReport()
    selection = CrossSectionSelection(source=Requirement('lxcat', 'hayashi/xe'), species='e / Xe')
    assert classify(process('E + Xe, Ionization', 'IONIZATION', species='e / Xe'), selection, report) == (XSecKind.REACTION, 'REACTION', 'XeIon1-electron-electron')
    assert 'single ionization' in report.notes[0]
    given = CrossSectionSelection(source=Requirement('lxcat', 'phelps/co2'), species='e / CO2', kinds={'E + CO2, Excitation': 'VIBRATION'})
    assert classify(process('E + CO2, Excitation', species='e / CO2'), given, report)[0] is vib  # the kind given in the recipe


def test_process_name_twice_complete_set_used() -> None:
    # Phelps N2 has 'E + N2 -> E + N2(rot), Excitation' twice: the one of the complete set is used, the note says why
    from piclas_db.build import BuildReport, add_cross_sections  # noqa: PLC0415
    from piclas_db.model import Database  # noqa: PLC0415
    from piclas_db.schema import Schema  # noqa: PLC0415
    from piclas_db.recipe import CrossSectionSelection  # noqa: PLC0415
    from piclas_db.resolve import Requirement  # noqa: PLC0415
    from piclas_db.sources.lxcat import LXCatFile, LXCatProcess  # noqa: PLC0415
    from piclas_db.store import StoreEntry  # noqa: PLC0415

    def rot(parameters: str, updated: str, points: int) -> LXCatProcess:
        data = np.column_stack([np.linspace(0.02, 1.0, points), np.full(points, 1.0e-21)])
        return LXCatProcess(database='Phelps database', type='EXCITATION', species='e / N2', process='E + N2 -> E + N2(rot), Excitation', parameters=parameters, updated=updated, data=data)

    other, complete = rot('E = 0.02 eV', '2012-10-15 06:39:48', 22), rot('E = 0.02 eV, complete set', '2012-10-15 06:34:13', 25)
    entry = StoreEntry(path=pathlib.Path('n2.xml'), meta={'file': 'lxcat/phelps/n2/n2.xml', 'sha256': '0' * 64})
    file = LXCatFile(processes=[other, complete])
    selection = CrossSectionSelection(source=Requirement(provider='lxcat', dataset='phelps/n2'), species='e / N2', database='Phelps', processes=['E + N2 -> E + N2(rot), Excitation'])
    database, report = Database(path='new.h5', schema=Schema.SPECIES_DATABASE), BuildReport()
    add_cross_sections(database, selection, [(other, file, entry), (complete, file, entry)], report)
    [xsec] = database.collision_pairs['N2-electron'].cross_sections
    assert (xsec.group, xsec.key, len(xsec.data)) == ('ROTATION', '0.02', 25)
    expected = (
        'N2-electron: ROTATION/0.02: E + N2 -> E + N2(rot), Excitation twice in Phelps database; the one of the complete set is used '
        '(updated 2012-10-15 06:34:13, 25 points), the other skipped (updated 2012-10-15 06:39:48, 22 points)'
    )
    assert report.notes == [expected]


def test_derive_structure() -> None:
    from piclas_db.derive import derive_structure  # noqa: PLC0415
    from piclas_db.model import Database, Species  # noqa: PLC0415
    from piclas_db.schema import Schema  # noqa: PLC0415

    database = Database(path='x.h5', schema=Schema.SPECIES_DATABASE)
    for name in ('N2', 'NOIon1', 'CO2', 'CH4', 'Ar', 'electron', 'H3Ion1'):
        database.species[name] = Species(name=name)
    database.species['CH4'].attributes |= {'SymmetryFactor': 12, 'LinearMolec': 0}  # from the CCCBDB page before (species_parameters)
    notes: list[str] = []
    derive_structure(database, {'H3Ion1': {'NumOfAtoms': 3}}, notes)
    attributes = {name: database.species[name].attributes for name in database.species}
    assert attributes['N2'] == {'InteractionID': 2, 'SymmetryFactor': 2}
    assert attributes['NOIon1'] == {'InteractionID': 20, 'PreviousState': 'NO', 'SymmetryFactor': 1}
    assert attributes['CH4'] == {'SymmetryFactor': 12, 'LinearMolec': 0, 'InteractionID': 2, 'NumOfAtoms': 5, 'PolyatomicMol': 1}
    assert attributes['CO2'] == {'InteractionID': 2, 'NumOfAtoms': 3, 'PolyatomicMol': 1}
    assert attributes['Ar'] == {'InteractionID': 1} and attributes['electron'] == {'InteractionID': 4}
    assert attributes['H3Ion1'] == {'InteractionID': 20, 'PreviousState': 'H3', 'PolyatomicMol': 1}  # NumOfAtoms given in the recipe
    assert database.species['N2'].provenance.reference == 'InteractionID: from the formula (molecule); SymmetryFactor: from the formula (homonuclear)'
    assert (database.species['NOIon1'].provenance.reference or '').startswith('InteractionID, PreviousState: from the formula (molecular ion, charge 1)')
    assert notes == ['structure: formula: no point group (CCCBDB page) for CO2 (LinearMolec, SymmetryFactor), H3Ion1 (LinearMolec, SymmetryFactor)']

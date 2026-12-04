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
import yaml

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.guide import guide, spectrum
from piclas_db.piclas_db import main
from piclas_db.readers import read_database
from piclas_db.rebuild import derive, lxcat_database, lxcat_species
from piclas_db.resolve import Requirement
from piclas_db.store import Store
from tests.test_import import LXCAT, NIST_CSV
# ==================================================================================================================================
# Old files written like create_xsec_db_lxcat.py and convert-csv-to-hdf5.py did (synthetic data from the test downloads)

INFO_ELASTIC = "{'SPECIES': 'e / Ar', 'PROCESS': 'E + Ar -> E + Ar, Elastic', 'PARAM.': 'm/M = 0.00001, complete set'}"
INFO_IONIZATION = "{'SPECIES': 'e / Ar', 'PROCESS': 'E + Ar -> E + E + Ar+, Ionization', 'PARAM.': 'E = 15.7 eV, complete set'}"


@pytest.fixture
def store(tmp_path: pathlib.Path) -> Store:
    downloads = tmp_path / 'Downloads'
    downloads.mkdir()
    (downloads / 'argon.txt').write_text(LXCAT)
    assert main(['import', '--source-dir', str(downloads), '--store', str(tmp_path / 'store')]) == 0
    return Store(tmp_path / 'store')


@pytest.fixture
def old_file(tmp_path: pathlib.Path) -> pathlib.Path:
    path = tmp_path / 'LXCat_Database_old.h5'
    with h5py.File(path, 'w') as h5:
        elastic = h5.create_dataset('Ar-electron/ELASTIC', data=np.array([[0.0, 1.0e-20], [10.0, 2.0e-20]]))
        elastic.attrs['Info'] = INFO_ELASTIC
        elastic.attrs['Reference'] = 'Test-A database, www.lxcat.net, retrieved on June 1, 2025.'
        ionization = h5.create_dataset('Ar-electron/REACTION/electron-electron-ArIon1', data=np.array([[15.7, 0.0], [100.0, 3.0e-20]]))
        ionization.attrs['Info'] = INFO_IONIZATION  # no reference, as written by create_xsec_db_lxcat.py
        backscatter = h5.create_dataset('Ar-ArIon1/BACKSCATTER', data=np.array([[0.0, 1.0e-18], [1.0, 5.0e-19]], dtype=np.float32))
        backscatter.attrs['Reference'] = np.array([['Test-B database, www.lxcat.net, retrieved on February 17, 2025.']], dtype=object)
        h5.create_dataset('Ne-electron/ELASTIC', data=np.array([[0.0, 1.0e-20], [1.0, 2.0e-20]]))  # no provenance at all
    return path


def test_guide(capsys: pytest.CaptureFixture[str], tmp_path: pathlib.Path) -> None:
    lines = guide(Requirement.parse('lxcat/biagi-v7.1+phelps/ar'))
    assert any('Biagi-v7.1, Phelps' in line for line in lines)
    assert any('https://nl.lxcat.net/data/set_type.php' in line for line in lines)
    assert not any('www.lxcat.net/' in line for line in lines)  # the old database links only show the news page
    assert any('not "Biagi (transcription' in line for line in lines)  # LXCat lists two Biagi databases
    assert any('lxcat/biagi-v7.1/ar' in line for line in guide(Requirement.parse('lxcat/biagi/ar')))
    assert any('Ar II' in line for line in guide(Requirement.parse('nist-asd/levels/arion1')))
    assert any('--custom gec' in line for line in guide(Requirement.parse('custom/gec')))
    assert [spectrum(name) for name in ('Ar', 'ArIon1', 'XeIon2', 'N2Ion1')] == ['Ar I', 'Ar II', 'Xe III', 'N2Ion1']

    assert main(['guide', 'lxcat/biagi-v7.1/xe']) == 0
    assert 'Xe' in capsys.readouterr().out
    assert main(['guide']) == 0  # no arguments, not a terminal: the overview of the guided sources
    assert main(['guide', 'nonsense']) == 1
    recipe = tmp_path / 'recipe.yaml'
    recipe.write_text('levels:\n  - source: nist-asd/levels/ar\n    species: Ar\n')
    pathlib.Path(tmp_path / 'store').mkdir(parents=True, exist_ok=True)  # a store given explicitly must exist
    assert main(['guide', '--recipe', str(recipe), '--store', str(tmp_path / 'store')]) == 0
    assert 'Ar I' in capsys.readouterr().out
    (tmp_path / 'Ar_I_levels.csv').write_text(NIST_CSV)
    main(['import', str(tmp_path / 'Ar_I_levels.csv'), '--store', str(tmp_path / 'store')])
    assert main(['guide', '--recipe', str(recipe), '--store', str(tmp_path / 'store')]) == 0
    assert 'nothing to download' in capsys.readouterr().out
    assert main(['guide', '--recipe', str(recipe), '--all', '--store', str(tmp_path / 'store')]) == 0


def test_provenance_parsing(old_file: pathlib.Path) -> None:
    database = read_database(old_file)
    elastic = database.collision_pairs['Ar-electron'].cross_sections[0]
    assert lxcat_database(elastic, None) == 'Test-A'
    assert lxcat_species(elastic, 'Ar-electron') == 'e / Ar'
    backscatter = database.collision_pairs['Ar-ArIon1'].cross_sections[0]
    assert lxcat_database(backscatter, None) == 'Test-B'
    assert lxcat_species(backscatter, 'Ar-ArIon1') == 'Ar^+ / Ar'
    assert lxcat_species(backscatter, 'Ar-electron') == 'e / Ar'  # without a header the pair name decides
    neon = database.collision_pairs['Ne-electron'].cross_sections[0]
    assert lxcat_database(neon, 'Parsed from xsec_collision.txt') is None


def test_derive(old_file: pathlib.Path, store: Store) -> None:
    derivation = derive(read_database(old_file), store)
    selections = {(selection.database, selection.species): selection for selection in derivation.recipe.cross_sections}
    assert set(selections) == {('Test-A', 'e / Ar'), ('Test-B', 'Ar^+ / Ar')}
    assert selections[('Test-A', 'e / Ar')].source.sha256 is not None  # pinned to the file found in the store
    assert derivation.unresolved == ['/Cross-Sections/Ne-electron/ELASTIC: no LXCat reference (no reference)']


def test_rebuild(old_file: pathlib.Path, store: Store, tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    output = tmp_path / 'rebuilt.h5'
    assert main(['rebuild', str(old_file), '-o', str(output), '--store', str(store.root), '--offline']) == 0
    out = capsys.readouterr().out
    assert 'copied (not rebuilt)  /Cross-Sections/Ne-electron/ELASTIC' in out
    assert 'renamed' in out  # electron-electron-ArIon1 -> ArIon1-electron-electron
    recipe = yaml.safe_load(output.with_suffix('.recipe.yaml').read_text())
    assert len(recipe['cross_sections']) == 2
    assert main(['build', str(output.with_suffix('.recipe.yaml')), '-o', str(tmp_path / 'again.h5'), '--store', str(store.root), '--offline']) == 0
    rebuilt = read_database(output)
    assert set(rebuilt.collision_pairs) == {'Ar-electron', 'Ar-ArIon1', 'Ne-electron'}
    assert main(['rebuild', str(old_file), '-o', str(output), '--store', str(store.root), '--offline']) == 1  # exists


def test_rebuild_missing_and_nothing(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    old = tmp_path / 'xenon.h5'
    with h5py.File(old, 'w') as h5:
        elastic = h5.create_dataset('Xe-electron/ELASTIC', data=np.array([[0.0, 1.0e-19], [1.0, 2.0e-19]]))
        elastic.attrs['Reference'] = 'Biagi-v7.1 database, www.lxcat.net, retrieved on July 14, 2025.'
        elastic.attrs['Info'] = "{'SPECIES': 'e / Xe'}"
    (tmp_path / 'store').mkdir()  # a store given explicitly must exist
    assert main(['rebuild', str(old), '-o', str(tmp_path / 'x.h5'), '--store', str(tmp_path / 'store'), '--offline']) == 1
    out = capsys.readouterr().out
    assert 'lxcat/biagi-v7.1/xe' in out and 'Deselect all databases' in out

    levels = tmp_path / 'levels.h5'
    with h5py.File(levels, 'w') as h5:
        h5.create_dataset('Ar', data=np.array([[1.0, 0.0], [5.0, 134000.0]]))
    assert main(['rebuild', str(levels), '-o', str(tmp_path / 'l.h5'), '--store', str(tmp_path / 'store'), '--offline']) == 1
    assert 'Ar I' in capsys.readouterr().out  # an atom: its levels from NIST ASD, without a NIST reference or option
    from piclas_db.rebuild import atomic_kind  # noqa: PLC0415

    assert [atomic_kind(name) for name in ('Ar', 'CIon5', 'CIon6', 'HIon1', 'HeIon2', 'N2', 'CO2', 'H2Ion1', 'electron')] == [
        'atom',
        'atom',
        'bare nucleus',
        'bare nucleus',
        'bare nucleus',
        'molecule',
        'molecule',
        'molecule',
        'molecule',
    ]
    assert main(['rebuild', str(tmp_path / 'missing.h5'), '-o', str(tmp_path / 'm.h5')]) == 1


def test_identify_by_lxcat_header(store: Store, tmp_path: pathlib.Path) -> None:
    # Cross-section without database name, but with the LXCat header (species, process, update time) of a download in the store
    path = tmp_path / 'no_reference.h5'
    with h5py.File(path, 'w') as h5:
        elastic = h5.create_dataset('Ar-electron/ELASTIC', data=np.array([[0.0, 1.0e-20], [10.0, 2.0e-20]]))
        elastic.attrs['Info'] = "{'SPECIES': 'e / Ar', 'PROCESS': 'E + Ar -> E + Ar, Elastic', 'UPDATED': '2020-01-01 00:00:00'}"
    derivation = derive(read_database(path), store)
    assert [(selection.database, selection.species) for selection in derivation.recipe.cross_sections] == [('Test-A', 'e / Ar')]
    assert derivation.unresolved == []


def test_guide_overview_and_menu(capsys: pytest.CaptureFixture[str]) -> None:
    """guide without arguments: the guided sources with what can be imported; in a terminal a menu (arrows, Enter)"""
    import io  # noqa: PLC0415

    from piclas_db.guide import choose, menu, overview  # noqa: PLC0415

    text = '\n'.join(overview())
    assert 'nifs' in text and 'not allowed in the store' in text and 'swarm and transport data' in text
    assert main(['guide', '--color', 'never']) == 0  # not a terminal: the overview
    assert 'Guided sources' in capsys.readouterr().out
    keys = iter(['down', 'down', 'up', 'enter'])
    assert choose([('a', 'A'), ('b', 'B'), ('c', 'C')], lambda: next(keys), io.StringIO()) == 'b'
    assert choose([('a', 'A')], lambda: 'quit', io.StringIO()) is None
    keys = iter(['up', 'enter'])  # from the first entry up: the last one (nifs)
    chosen = menu(ask=lambda prompt: '', read=lambda: next(keys))
    assert chosen is not None and str(chosen) == 'nifs/xe-ionization'
    out = '\n'.join(guide(chosen))
    assert 'four weeks' in out and 'Krishnakumar' in out and 'the papers NIFS cites' in out


def test_guides_are_text() -> None:
    """Every capability of guides.yaml is a sentence (a colon in an unquoted YAML item makes it a mapping)"""
    from piclas_db.guide import guides  # noqa: PLC0415

    for name, provider in guides().items():
        for item in [*provider.get('imports', []), *provider.get('not_yet', []), *provider.get('steps', [])]:
            assert isinstance(item, str), (name, item)


def test_guide_selection_of_automatic_downloads(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """NIST ASD in the menu: a check list of the default species (those in the store unselected), Space, a, e (by hand), Enter;
    then the one-line fetch command"""
    import io  # noqa: PLC0415

    from piclas_db.guide import automatic, guides, select_many, symbol  # noqa: PLC0415

    assert [symbol(name) for name in ('Ar', 'ArIon1', 'CIon2', 'N2Ion1', 'CO2', 'HeIon2', 'electron')] == ['Ar', 'Ar⁺', 'C²⁺', 'N₂⁺', 'CO₂', 'He²⁺', 'e⁻']

    keys = iter(['down', ' ', 'e', 'enter'])  # unselect b, add d by hand
    chosen = select_many([('a', ('a', 'A'), True), ('b', ('b', 'B'), True), ('c', ('c', 'C'), False)], lambda: next(keys), io.StringIO(), ask=lambda prompt: 'd, a', header=('name', 'what'))
    assert chosen == ['a', 'd']
    keys = iter(['a', 'a', 'enter'])  # all, none
    assert select_many([('a', ('a', 'A'), True), ('b', ('b', 'B'), False)], lambda: next(keys), io.StringIO()) == []
    keys = iter(['enter'])
    answers = iter(['n'])  # do not download now
    store = Store(tmp_path / 'store')
    assert automatic('nist-asd', guides()['nist-asd'], lambda prompt: next(answers), lambda: next(keys), store) is None
    out = capsys.readouterr().out
    assert 'piclas-db fetch --need nist-asd/levels/ar nist-asd/levels/arion1' in out and 'nist-asd/levels/xeion1' in out
    assert 'symbol' in out and 'piclas' in out and 'NIST' in out and 'Ar⁺' in out and 'Ar II' in out


def test_guide_atct_default_ids(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """ATcT: a check list of known IDs (symbol, PICLas name, ATcT ID), a typed ID kept as typed; the fetch command with the IDs as
    the store names them; atct_id_of takes both forms"""
    from piclas_db.guide import automatic, guides  # noqa: PLC0415
    from piclas_db.sources.identify import atct_id_of  # noqa: PLC0415

    assert atct_id_of('630-08-0-0') == '630-08-0*0' and atct_id_of('630-08-0*0') == '630-08-0*0'  # 0.86: '630-08*0*0'
    keys = iter(['a', 'e', 'enter'])  # none, then one typed
    answers = iter(['74-82-8*0', 'n'])
    assert automatic('atct', guides()['atct'], lambda prompt: next(answers), lambda: next(keys), Store(tmp_path / 'store')) is None
    out = capsys.readouterr().out
    assert 'ATcT ID' in out and 'Ar⁺' in out and '14791-69-6*0' in out and 'H₃⁺' in out
    assert 'piclas-db fetch --need atct/74-82-8-0' in out and '# downloads them into the store' in out


N2_HEADER = (
    'SPECIES: e / N2\nPROCESS: E + N2 -> E + N2({state}), {suffix}\nPARAM.:  E = {e} eV, complete set\nCOMMENT: Vibrational N2 {comment}-CARTWRIGHT 1977.\nUPDATED: {updated}\nCOLUMNS: Energy (eV) | Cross section (m2)\n'
)
N2_PROCESSES = (('B3', 'Excitation', 7.35, 'B3PI', '2010-02-25 15:22:09'), ('W3', 'Vibrational Excitation', 7.36, 'W3DELTA', '2010-02-25 15:22:45'))


def test_rebuild_regrouped_excitations_not_copied(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    # The old file has the electronic excitations N2(B3), N2(W3) as VIBRATION (A33, Phelps); the rebuild makes them ELECTRONIC and
    # must not copy the old VIBRATION datasets as well (PICLas would count each excitation twice)
    blocks = ''.join(
        f'EXCITATION\nN2 -> N2({state})\n {e}\n'
        + N2_HEADER.format(state=state, suffix=suffix, e=e, comment=comment, updated=updated)
        + f'-----------------------------\n {e}\t0.0\n 1.0e+2\t1.0e-21\n-----------------------------\n\n'
        for state, suffix, e, comment, updated in N2_PROCESSES
    )
    text = LXCAT.split('xxxx', 1)[0].replace('Test-A database', 'Phelps database').replace('- Test-B database, www.lxcat.net, retrieved on June 1, 2026.\n', '')
    downloads = tmp_path / 'Downloads'
    downloads.mkdir()
    (downloads / 'n2.txt').write_text(text + 'x' * 56 + '\nDATABASE:         Phelps database\nPERMLINK:         www.lxcat.net/Phelps\n' + 'x' * 56 + '\n\n' + blocks + 'x' * 56 + '\n')
    assert main(['import', '--source-dir', str(downloads), '--store', str(tmp_path / 'store')]) == 0
    old = tmp_path / 'old.h5'
    with h5py.File(old, 'w') as h5:
        for state, suffix, e, _, updated in N2_PROCESSES:
            dataset = h5.create_dataset(f'Cross-Sections/N2-electron/VIBRATION/{e}', data=np.array([[e, 0.0], [100.0, 1.0e-21]]))
            header = {'SPECIES': 'e / N2', 'PROCESS': f'E + N2 -> E + N2({state}), {suffix}', 'PARAM.': f'E = {e} eV, complete set', 'UPDATED': updated}
            dataset.attrs['Info'] = str(header)
        h5['Cross-Sections/N2-electron'].attrs['Reference'] = 'Phelps database, www.lxcat.net, retrieved on February 18, 2020.'
    capsys.readouterr()
    assert main(['rebuild', str(old), '-o', str(tmp_path / 'new.h5'), '--allow-unreviewed', '--store', str(tmp_path / 'store')]) == 0
    out = capsys.readouterr().out
    with h5py.File(tmp_path / 'new.h5') as h5:
        assert sorted(h5['Cross-Sections/N2-electron/ELECTRONIC']) == ['7.35', '7.36']
        assert 'VIBRATION' not in h5['Cross-Sections/N2-electron']
    assert 'regrouped (not copied)  /Cross-Sections/N2-electron/VIBRATION/7.36 -> ELECTRONIC/7.36 (E + N2 -> E + N2(W3), Vibrational Excitation)' in out
    assert 'copied (not rebuilt)  /Cross-Sections/N2-electron/VIBRATION' not in out


def test_identify_changed_lxcat_text(tmp_path: pathlib.Path) -> None:
    # The old header of N2(W3) names another type and update time than the current download: identified by species and threshold
    blocks = ''.join(
        f'EXCITATION\nN2 -> N2({state})\n {e}\n'
        + N2_HEADER.format(state=state, suffix='Excitation', e=e, comment=comment, updated='2024-01-01 00:00:00')
        + f'-----------------------------\n {e}\t0.0\n 1.0e+2\t1.0e-21\n-----------------------------\n\n'
        for state, _, e, comment, _ in N2_PROCESSES
    )
    downloads = tmp_path / 'Downloads'
    downloads.mkdir()
    head = LXCAT.split('xxxx', 1)[0].replace('Test-A database', 'Phelps database').replace('- Test-B database, www.lxcat.net, retrieved on June 1, 2026.\n', '')
    (downloads / 'n2.txt').write_text(head + 'x' * 56 + '\nDATABASE:         Phelps database\nPERMLINK:         www.lxcat.net/Phelps\n' + 'x' * 56 + '\n\n' + blocks + 'x' * 56 + '\n')
    assert main(['import', '--source-dir', str(downloads), '--store', str(tmp_path / 'store')]) == 0
    old = tmp_path / 'old.h5'
    with h5py.File(old, 'w') as h5:
        for state, suffix, e, _, updated in N2_PROCESSES:
            dataset = h5.create_dataset(f'Cross-Sections/N2-electron/VIBRATION/{e}', data=np.array([[e, 0.0], [100.0, 1.0e-21]]))
            dataset.attrs['Info'] = str({'SPECIES': 'e / N2', 'PROCESS': f'E + N2 -> E + N2({state}), {suffix}', 'PARAM.': f'E = {e} eV, complete set', 'UPDATED': updated})
    derivation = derive(read_database(old), Store(tmp_path / 'store'))
    [selection] = derivation.recipe.cross_sections
    assert selection.database == 'Phelps'
    assert selection.processes == ['E + N2 -> E + N2(B3), Excitation', 'E + N2 -> E + N2(W3), Excitation']
    assert len(derivation.unresolved) == 2
    assert all('identified by threshold' in line for line in derivation.unresolved)
    # the rebuild: both ELECTRONIC, the old VIBRATION datasets not copied (W3's old header has another type than the download)
    assert main(['rebuild', str(old), '-o', str(tmp_path / 'new.h5'), '--allow-unreviewed', '--store', str(tmp_path / 'store')]) == 0
    with h5py.File(tmp_path / 'new.h5') as h5:
        assert sorted(h5['Cross-Sections/N2-electron/ELECTRONIC']) == ['7.35', '7.36']
        assert 'VIBRATION' not in h5['Cross-Sections/N2-electron']

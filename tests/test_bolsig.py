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
"""BOLSIG+: installation from the ZIP, input, output, the run as automatic provider and the rebuild of /Diffusion-Coefficients.
The program is replaced by a script that writes a result in BOLSIG+'s E/N format (the real bolsigminus may not be redistributed)"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import pathlib
import zipfile

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import h5py
import numpy as np
import pytest

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.piclas_db import main
from piclas_db.readers import read_database
from piclas_db.sources import bolsig
from piclas_db.sources.lxcat import load_lxcat
from piclas_db.store import Store
from tests.test_import import LXCAT
# ==================================================================================================================================

# A result in the E/N format as BOLSIG+ 07/2024 writes it (shortened): conditions, then one table per quantity; Fortran numbers with
# three-digit exponents without E
OUTPUT = """BOLSIG+ version: 07/2024
Collision input data:
--------------------------------------------------
Ar
collisions.txt

E/N (Td)      \tElectric field / N (Td)
0.100000\t0.100000
1000.00\t1000.00


E/N (Td)\tMean energy (eV)
0.100000\t0.788501
1000.00\t15.1000


E/N (Td)\tMobility *N (1/m/V/s)
0.100000\t0.164012E+26
1000.00\t0.590584E+24


E/N (Td)\tDiffusion coefficient *N (1/m/s)
0.100000\t0.246286E+26
1000.00\t0.683670E+25


E/N (Td)\tTownsend ioniz. coef. alpha/N (m2)
0.100000\t-0.272970-206
1000.00\t0.244039E-19

"""
FAKE = (
    '#!/bin/sh\n# stands in for bolsigminus: reads nothing, writes the result and the log\ncat > output.dat <<\'X\'\n'
    + OUTPUT
    + "X\nprintf 'BOLSIG+ script file: script.txt\\nSAVERESULTS\\noutput.dat\\nFINISHED\\n' > bolsiglog.txt\n"
)


@pytest.fixture
def program(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> pathlib.Path:
    """BOLSIG+ installed from a ZIP in ~/Downloads (the fake program), in a data directory of the test"""
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'data'))
    downloads = tmp_path / 'Downloads'
    downloads.mkdir()
    with zipfile.ZipFile(downloads / 'bolsigplus072024-linux.zip', 'w') as zipped:
        zipped.writestr('bolsigminus', FAKE)
        zipped.writestr('bolsigdoc0724.pdf', 'documentation')
    archive = bolsig.find_zip([downloads])
    assert archive is not None and archive.name == 'bolsigplus072024-linux.zip'
    installed = bolsig.install(archive)
    assert bolsig.installed() == installed and bolsig.version() == '07/2024'
    return installed


def test_numbers_settings_output() -> None:
    assert [bolsig.number(text) for text in ('0.136000E-04', '1.00000', '-0.272970-206', '12')] == pytest.approx([1.36e-5, 1.0, -2.7297e-207, 12.0])
    settings = bolsig.parse_settings('Tgas 293 K, E/N 0.1-1000 Td, 13 points, exponential')
    assert (settings.gas_temperature, settings.en_min, settings.en_max, settings.points, settings.distribution) == (293.0, 0.1, 1000.0, 13, 3)
    assert settings.parameters() == [['Tgas', '293K'], ['EEDF', 'non-Maxwellian'], ['Point distribution', 'Exponential']]
    result = bolsig.parse_output(OUTPUT)
    assert result.version == '07/2024'
    found = bolsig.datasets(result)
    assert set(found) == {'MOBILITY', 'DIFFUSION', 'IONIZATION', 'ENERGY'}
    assert found['MOBILITY'][0].tolist() == pytest.approx([0.1, 1.64012e25]) and found['IONIZATION'][1].tolist() == pytest.approx([1000.0, 2.44039e-20])
    with pytest.raises(bolsig.BolsigError):
        bolsig.parse_output('no result')


def test_input_and_script(tmp_path: pathlib.Path) -> None:
    (tmp_path / 'ar.txt').write_text(LXCAT)
    processes = [process for process in load_lxcat(tmp_path / 'ar.txt').processes if process.database.startswith('Test-A')]
    chosen = bolsig.select(processes, 'Ar')
    assert [process.type for process in chosen] == ['ELASTIC', 'IONIZATION']  # the ion data (Ar^+ / Ar) of Test-B are not e / Ar
    text = bolsig.cross_sections(chosen, 'Ar')
    assert text.startswith('ELASTIC\nAr\n1.000000e-05\nPROCESS: E + Ar -> E + Ar, Elastic\n')
    assert '\nIONIZATION\nAr\n15.7\n' in text and text.count('-' * 30) == 4
    script = bolsig.script(bolsig.Settings(300.0, 0.1, 1000.0, 13, 3), 'collisions.txt', 'Ar', 'output.dat')
    assert 'collisions.txt   / File\nAr   / Species' in script and '0.1 1000   / Min Max\n13   / Number\n3   / Type' in script
    assert '\n4   / Format' in script and script.rstrip().endswith('END')


def test_install_rejects_other_zip(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'data'))
    with zipfile.ZipFile(tmp_path / 'bolsigplus072024-windows.zip', 'w') as zipped:
        zipped.writestr('bolsigplus.exe', 'windows')
    with pytest.raises(bolsig.BolsigError, match='no program bolsigminus'):
        bolsig.install(tmp_path / 'bolsigplus072024-windows.zip')


def test_fetch_and_rebuild_diffusion(program: pathlib.Path, tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    # fetch --need bolsig/test-a/ar runs the (fake) program on the stored cross-sections; rebuild builds the diffusion set from it
    monkeypatch.chdir(tmp_path)
    downloads = tmp_path / 'lxcat'
    downloads.mkdir()
    (downloads / 'argon.txt').write_text(LXCAT)
    store = tmp_path / 'store'
    assert main(['import', '--source-dir', str(downloads), '--store', str(store)]) == 0
    capsys.readouterr()
    assert main(['fetch', '--need', 'bolsig/test-a/ar', '--store', str(store)]) == 0
    out = capsys.readouterr().out
    assert 'Review before committing:' in out and str(tmp_path / 'bolsig-test-a-ar.check.pdf') in out
    assert (tmp_path / 'bolsig-test-a-ar.check.pdf').stat().st_size > 1000  # the picture of the four quantities
    assert 'added to the store, not committed yet:' in out and '.txt.meta.yaml' in out
    assert main(['fetch', '--need', 'bolsig/test-a/ar', '--store', str(store)]) == 0
    out = capsys.readouterr().out
    assert 'already in the store' in out and 'not downloaded or computed again' in out and 'Review before committing' not in out
    from piclas_db.resolve import bolsig_entry  # noqa: PLC0415
    from piclas_db.resolve import Requirement as Needed  # noqa: PLC0415

    first = next(entry for entry in Store(store).entries() if entry.meta.get('provider') == 'bolsig')
    again = bolsig_entry(Store(store), Needed('bolsig', 'test-a/ar'), program)  # run again by hand: the same result
    assert again.relative == first.relative and 'the same result is already in the store' in capsys.readouterr().out
    assert len([entry for entry in Store(store).entries() if entry.meta.get('provider') == 'bolsig']) == 1
    [entry] = [entry for entry in Store(store).entries() if entry.meta.get('provider') == 'bolsig']
    assert entry.meta['dataset'] == 'test-a/ar' and entry.meta['bolsig_version'] == '07/2024' and entry.meta['settings_from'] == 'defaults'
    assert entry.meta['processes'] == ['E + Ar -> E + Ar, Elastic', 'E + Ar -> E + E + Ar+, Ionization']
    assert 'READCOLLISIONS' in entry.meta['script'] and entry.meta['cross_sections_from'].startswith('lxcat/test-a+test-b/ar/')
    old = tmp_path / 'old.h5'
    with h5py.File(old, 'w') as h5:
        group = h5.create_group('Diffusion-Coefficients/Ar-electron/Test-A')
        group.attrs['* Parameters'] = np.array([['Tgas', '300K\n'], ['EEDF', 'non-Maxwellian\n'], ['Point distribution', 'Exponential']], dtype=object)
        for name, values in (('DIFFUSION', [[0.1, 2.5e25], [1000.0, 6.8e24]]), ('MOBILITY', [[0.1, 1.64e25], [1000.0, 5.9e23]]), ('IONIZATION', [[0.1, 0.0], [1000.0, 2.44e-20]])):
            group.create_dataset(name, data=np.array(values))
        elastic = h5.create_dataset('Cross-Sections/Ar-electron/ELASTIC', data=np.array([[0.0, 1.0e-20], [10.0, 2.0e-20]]))
        elastic.attrs['Info'] = "{'SPECIES': 'e / Ar', 'PROCESS': 'E + Ar -> E + Ar, Elastic', 'PARAM.': 'm/M = 0.00001, complete set'}"
        elastic.attrs['Reference'] = 'Test-A database, www.lxcat.net, retrieved on June 1, 2025.'
    capsys.readouterr()
    assert main(['rebuild', str(old), '-o', str(tmp_path / 'new.h5'), '--store', str(store), '--offline']) == 0
    out = capsys.readouterr().out
    assert '/Diffusion-Coefficients/Ar-electron/Test-A: copied' not in out
    rebuilt = read_database(tmp_path / 'new.h5')
    [diffusion] = rebuilt.diffusion
    assert (diffusion.pair, diffusion.database, sorted(diffusion.datasets)) == ('Ar-electron', 'Test-A', ['DIFFUSION', 'IONIZATION', 'MOBILITY'])
    assert diffusion.datasets['MOBILITY'][0].tolist() == pytest.approx([0.1, 1.64012e25])
    assert (diffusion.provenance.reference or '').startswith('BOLSIG+ 07/2024 (G. J. M. Hagelaar and L. C. Pitchford')
    assert '/Diffusion' in out and 'BOLSIG+ 07/2024 (Test-A)' in out  # the overview names the group, the details the source


def test_rebuild_without_bolsig_copies(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'data'))
    monkeypatch.setenv('PATH', '/usr/bin:/bin')
    downloads = tmp_path / 'lxcat'
    downloads.mkdir()
    (downloads / 'argon.txt').write_text(LXCAT)
    assert main(['import', '--source-dir', str(downloads), '--store', str(tmp_path / 'store')]) == 0
    old = tmp_path / 'old.h5'
    with h5py.File(old, 'w') as h5:
        h5.create_group('Diffusion-Coefficients/N2-electron/Phelps').create_dataset('MOBILITY', data=np.array([[0.001, 3.7e25], [1000.0, 6.3e23]]))
        elastic = h5.create_dataset('Cross-Sections/Ar-electron/ELASTIC', data=np.array([[0.0, 1.0e-20], [10.0, 2.0e-20]]))
        elastic.attrs['Info'] = "{'SPECIES': 'e / Ar', 'PROCESS': 'E + Ar -> E + Ar, Elastic', 'PARAM.': 'm/M = 0.00001, complete set'}"
        elastic.attrs['Reference'] = 'Test-A database, www.lxcat.net, retrieved on June 1, 2025.'
    capsys.readouterr()
    assert main(['rebuild', str(old), '-o', str(tmp_path / 'new.h5'), '--store', str(tmp_path / 'store'), '--offline']) == 0
    out = capsys.readouterr().out
    assert '/Diffusion-Coefficients/N2-electron/Phelps: no BOLSIG+ result in the store and BOLSIG+ not installed: piclas-db guide bolsig/phelps/n2' in out
    assert len(read_database(tmp_path / 'new.h5').diffusion) == 1  # copied
    assert 'N2-electron/Phelps' in out.split('/Diffusion-Coefficients ═')[1]  # listed as copied


def test_zip_folders(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # ~/Downloads, ~/Desktop and the current directory; the newest ZIP of all
    import os  # noqa: PLC0415

    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    work = tmp_path / 'work'
    for folder in (tmp_path / 'home' / 'Desktop', work):
        folder.mkdir(parents=True)
    monkeypatch.chdir(work)
    assert bolsig.zip_folders() == [tmp_path / 'home' / 'Downloads', tmp_path / 'home' / 'Desktop', work]
    assert bolsig.find_zip() is None
    older, newer = tmp_path / 'home' / 'Desktop' / 'bolsigplus122019-linux.zip', work / 'bolsigplus072024-linux.zip'
    for number, path in enumerate((older, newer)):
        path.write_bytes(b'zip')
        os.utime(path, (1.0e9 + number, 1.0e9 + number))
    assert bolsig.find_zip() == newer


def test_compare_curves() -> None:
    from piclas_db.compare import compare_transport  # noqa: PLC0415

    old = np.array([[0.1, 2.508e25], [1.0, 1.0e25], [1000.0, 6.495e24]])
    same = compare_transport('/Diffusion-Coefficients/Ar-electron/Biagi-v7.1/DIFFUSION', old, old * [1.0, 1.0001], 1.0e-6)[0]
    assert same.curve is not None and same.curve.same_grid and same.curve.median == pytest.approx(1.0e-4)
    finer = np.array([[0.1, 2.508e25], [0.3, 1.5e25], [1.0, 1.02e25], [10.0, 8.0e24], [1000.0, 6.495e24]])
    other = compare_transport('/Diffusion-Coefficients/Ar-electron/Biagi-v7.1/DIFFUSION', old, finer, 1.0e-6)[0]
    assert other.curve is not None and not other.curve.same_grid and other.curve.compared == 3
    assert other.curve.largest == pytest.approx(0.02) and other.curve.at == pytest.approx(1.0)
    ionization = np.array([[0.1, 0.0], [1000.0, 2.494e-20]])
    assert compare_transport('/x/IONIZATION', ionization, ionization * [1.0, 1.0], 1.0e-6) == []  # identical, zeros left out


def test_compare_ionization_tail() -> None:
    # the onset of the ionization coefficient: a factor 20 at 4e-13 of the largest value is tail (below 1e-6), not a difference
    from piclas_db.compare import compare_transport  # noqa: PLC0415

    old = np.array([[1.0, 0.0], [5.0, 1.0e-32], [20.0, 1.0e-24], [100.0, 1.0e-21], [1000.0, 2.494e-20]])
    new = old + [[0.0, 0.0], [0.0, 1.9e-31], [0.0, 0.0], [0.0, 1.0e-22], [0.0, 0.0]]
    [difference] = compare_transport('/Diffusion-Coefficients/He-electron/Phelps/IONIZATION', old, new, 1.0e-6)
    assert difference.curve is not None and difference.curve.tail == 1 and difference.curve.largest == pytest.approx(0.1)
    assert '1 value(s) below 1e-06 of the largest not compared' in difference.message

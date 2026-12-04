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
"""BOLSIG+ (Hagelaar and Pitchford 2005): electron transport coefficients computed from a cross-section set, for
/Diffusion-Coefficients

BOLSIG+ is free software that may not be redistributed: the user downloads the Linux ZIP from https://www.bolsig.laplace.univ-tlse.fr
(e.g. bolsigplus072024-linux.zip); piclas-db installs the console program 'bolsigminus' from it into its own data directory (not
into the store) and runs it:

* the cross-section input is written from an LXCat download in the store: the processes of one database for one target, electron
  impact only, the 'complete set' where the database marks one (a download may hold several databases: biagi-v7.1+phelps/ar)
* the script uses the settings of the run (gas temperature, E/N range, number of points, point distribution); the other conditions
  are BOLSIG+'s standard ones (DC field, no Coulomb collisions, temporal growth, 100 grid points, automatic grid)
* the output in the 'E/N' format (one table per quantity) holds the conditions and every input cross-section: it is stored as the
  original file of 'bolsig/<database>/<target>', the script and the source download in its meta data

Quantities taken for PICLas: Mobility *N (1/m/V/s) -> MOBILITY, Diffusion coefficient *N (1/m/s) -> DIFFUSION, Townsend ioniz.
coef. alpha/N (m2) -> IONIZATION, Mean energy (eV) -> ENERGY.
"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import os
import pathlib
import re
import shutil
import subprocess
import zipfile
from dataclasses import dataclass, field
from typing import Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import numpy as np

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.sources.lxcat import LXCatProcess
# ==================================================================================================================================

URL = 'https://www.bolsig.laplace.univ-tlse.fr'
ZIP_PATTERN = 'bolsigplus*linux*.zip'
REFERENCE = 'G. J. M. Hagelaar and L. C. Pitchford, Plasma Sources Sci. Technol. 14, 722 (2005), doi:10.1088/0963-0252/14/4/011'
QUANTITIES = {  # PICLas dataset -> BOLSIG+ output quantity (E/N format)
    'MOBILITY': 'Mobility *N (1/m/V/s)',
    'DIFFUSION': 'Diffusion coefficient *N (1/m/s)',
    'IONIZATION': 'Townsend ioniz. coef. alpha/N (m2)',
    'ENERGY': 'Mean energy (eV)',
}
DISTRIBUTIONS = {1: 'Linear', 2: 'Quadratic', 3: 'Exponential'}
TIMEOUT = 1800  # s for one run (a series of 100 points takes seconds to minutes)


class BolsigError(Exception):
    """BOLSIG+ is not installed, cannot be run, or its output cannot be read"""


# ----------------------------------------------------------------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Settings:
    gas_temperature: float = 300.0  # K
    en_min: float = 0.001  # Td
    en_max: float = 1000.0
    points: int = 100
    distribution: int = 3  # 1 linear, 2 quadratic, 3 exponential

    def parameters(self) -> list[list[str]]:
        """The attribute '* Parameters' of a /Diffusion-Coefficients set (as in SpeciesDatabase.h5)"""
        return [['Tgas', f'{self.gas_temperature:g}K'], ['EEDF', 'non-Maxwellian'], ['Point distribution', DISTRIBUTIONS[self.distribution]]]

    def describe(self) -> str:
        return f'Tgas {self.gas_temperature:g} K, E/N {self.en_min:g}-{self.en_max:g} Td, {self.points} points, {DISTRIBUTIONS[self.distribution].lower()}'


def parse_settings(text: str) -> Settings:
    """'Tgas 300 K, E/N 0.1-1000 Td, 13 points' (a preset of the guide) -> Settings; missing parts keep the defaults"""
    values: dict[str, float] = {}
    if match := re.search(r'Tgas\s*([\d.]+)', text):
        values['gas_temperature'] = float(match.group(1))
    if match := re.search(r'E/N\s*([\d.eE+-]+)\s*-\s*([\d.eE+]+)', text):
        values['en_min'], values['en_max'] = float(match.group(1)), float(match.group(2))
    if match := re.search(r'(\d+)\s*points', text):
        values['points'] = int(match.group(1))
    distribution = next((number for number, name in DISTRIBUTIONS.items() if name.lower() in text.lower()), 3)
    return Settings(**values, distribution=distribution)  # ty: ignore[invalid-argument-type]


# ----------------------------------------------------------------------------------------------------------------------------------
# Installation
# ----------------------------------------------------------------------------------------------------------------------------------
def install_dir() -> pathlib.Path:
    """piclas-db's data directory for BOLSIG+ ($XDG_DATA_HOME/piclas-db/bolsig, else ~/.local/share/piclas-db/bolsig)"""
    base = pathlib.Path(os.environ.get('XDG_DATA_HOME') or pathlib.Path.home() / '.local' / 'share')
    return base / 'piclas-db' / 'bolsig'


def installed() -> Optional[pathlib.Path]:
    """The bolsigminus program: installed by piclas-db, else on the PATH (None: not available)"""
    own = install_dir() / 'bolsigminus'
    if own.is_file() and os.access(own, os.X_OK):
        return own
    found = shutil.which('bolsigminus')
    return pathlib.Path(found) if found else None


def version() -> str:
    """Version of the installed BOLSIG+ (from the ZIP's name, e.g. bolsigplus072024 -> 07/2024), 'unknown' otherwise"""
    path = install_dir() / 'version.txt'
    return path.read_text(encoding='utf-8').strip() if path.is_file() else 'unknown'


def zip_folders() -> list[pathlib.Path]:
    """Where piclas-db looks for the downloaded ZIP: ~/Downloads, ~/Desktop and the current directory"""
    return [pathlib.Path.home() / 'Downloads', pathlib.Path.home() / 'Desktop', pathlib.Path.cwd()]


def find_zip(folders: Optional[list[pathlib.Path]] = None) -> Optional[pathlib.Path]:
    """The newest BOLSIG+ Linux ZIP in the folders (default: zip_folders())"""
    candidates = [path for folder in folders or zip_folders() if folder.is_dir() for path in folder.glob(ZIP_PATTERN)]
    return max(candidates, key=lambda path: path.stat().st_mtime, default=None)


def install(archive: pathlib.Path) -> pathlib.Path:
    """Install bolsigminus from the BOLSIG+ Linux ZIP into install_dir(); returns the program"""
    target = install_dir()
    try:
        with zipfile.ZipFile(archive) as zipped:
            member = next((name for name in zipped.namelist() if pathlib.PurePosixPath(name).name == 'bolsigminus'), None)
            if member is None:
                raise BolsigError(f'{archive.name}: no program bolsigminus in the ZIP (the Linux version is bolsigplus<date>-linux.zip)')
            target.mkdir(parents=True, exist_ok=True)
            program = target / 'bolsigminus'
            program.write_bytes(zipped.read(member))
    except zipfile.BadZipFile as e:
        raise BolsigError(f'{archive.name}: not a ZIP file ({e})') from e
    program.chmod(0o755)
    stamp = re.search(r'(\d{2})(\d{4})', archive.name)
    (target / 'version.txt').write_text(f'{stamp.group(1)}/{stamp.group(2)}' if stamp else archive.stem, encoding='utf-8')
    return program


# ----------------------------------------------------------------------------------------------------------------------------------
# Input
# ----------------------------------------------------------------------------------------------------------------------------------
KEYWORDS = ('ELASTIC', 'EFFECTIVE', 'IONIZATION', 'ATTACHMENT', 'EXCITATION')


def select(processes: list[LXCatProcess], target: str) -> list[LXCatProcess]:
    """The processes of one target for the input: electron impact on the target ('e / Ar'), BOLSIG+ collision types; the
    'complete set' where some processes are marked as one (Phelps N2: N2(rot) twice, once in the complete set)"""
    chosen = [process for process in processes if process.species.replace(' ', '').lower() == f'e/{target}'.lower() and process.type.upper() in KEYWORDS]
    complete = [process for process in chosen if 'complete set' in process.parameters]
    return complete or chosen


def parameter(text: str, name: str) -> Optional[float]:
    match = re.search(rf'{re.escape(name)}\s*=\s*([0-9.eE+-]+)', text)
    return float(match.group(1)) if match else None


def cross_sections(processes: list[LXCatProcess], target: str) -> str:
    """The BOLSIG+ input of the processes (format of its documentation: keyword, target, parameter line, comments, table)"""
    blocks = []
    for process in processes:
        keyword = process.type.upper()
        lines = [keyword, target]
        if keyword in ('ELASTIC', 'EFFECTIVE'):
            ratio = parameter(process.parameters, 'm/M')
            if ratio is None:
                raise BolsigError(f'{process.process}: no mass ratio (m/M) in PARAM.: {process.parameters}')
            lines.append(f'{ratio:.6e}')
        elif keyword in ('IONIZATION', 'EXCITATION'):
            energy = parameter(process.parameters, 'E')
            if energy is None:
                raise BolsigError(f'{process.process}: no threshold (E = ... eV) in PARAM.: {process.parameters}')
            lines.append(f'{energy:g}')
        lines += [f'PROCESS: {process.process}', f'PARAM.: {process.parameters}', *(f'COMMENT: {comment}' for comment in process.comments)]
        if process.updated:
            lines.append(f'UPDATED: {process.updated}')
        lines.append('-' * 30)
        lines += [f'{energy:.6e}\t{value:.6e}' for energy, value in np.asarray(process.data, dtype=float)]
        lines.append('-' * 30)
        blocks.append('\n'.join(lines))
    return '\n\n'.join(blocks) + '\n'


def script(settings: Settings, collisions: str, target: str, output: str) -> str:
    """The bolsigminus script of one run series (CONDITIONS in the fixed order of the documentation, BOLSIG+ 07/2024)"""
    return f"""! piclas-db: BOLSIG+ run of {target}, {settings.describe()}
/NOSCREEN

READCOLLISIONS
{collisions}   / File
{target}   / Species
1   / Extrapolate: 0= No 1= Yes

CONDITIONS
10.   / Electric field / N (Td)
0.   / Angular field frequency / N (m3/s)
0.   / Cosine of E-B field angle
{settings.gas_temperature:g}   / Gas temperature (K)
{settings.gas_temperature:g}   / Excitation temperature (K)
0.   / Transition energy (eV)
0.   / Ionization degree
1e18   / Gas particle density (1/m3)
1.   / Ion charge parameter
1.   / Ion/neutral mass ratio
1   / e-e momentum effects: 0=No; 1=Yes*
1   / Energy sharing: 1=Equal*; 2=One takes all
1   / Growth: 1=Temporal*; 2=Spatial; 3=Not included; 4=Grad-n expansion
0.   / Maxwellian mean energy (eV)
100   / # of grid points
0   / Manual grid: 0=No; 1=Linear; 2=Parabolic
200.   / Manual maximum energy (eV)
1e-10   / Precision
1e-4   / Convergence
1000   / Maximum # of iterations
1.   / Gas composition fractions
1   / Normalize composition to unity: 0=No; 1=Yes

RUNSERIES
1   / Variable: 1=E/N; 2=Mean energy; 3=Maxwellian energy
{settings.en_min:g} {settings.en_max:g}   / Min Max
{settings.points}   / Number
{settings.distribution}   / Type: 1=Linear; 2=Quadratic; 3=Exponential

SAVERESULTS
{output}   / File
4   / Format: 1=Run by run; 2=Combined; 3=Separate; 4=E/N; 5=Energy; 7=PLASIMO
1   / Conditions: 0=No; 1=Yes
1   / Transport coefficients: 0=No; 1=Yes
0   / Rate coefficients: 0=No; 1=Yes
0   / Reverse rate coefficients: 0=No; 1=Yes
0   / Energy loss coefficients: 0=No; 1=Yes
0   / Distribution function: 0=No; 1=Yes
0   / Skip failed runs: 0=No; 1=Yes

END
"""


@dataclass
class Run:
    output: str  # the result file (E/N format)
    script: str
    log: str


def run(program: pathlib.Path, settings: Settings, processes: list[LXCatProcess], target: str, directory: pathlib.Path) -> Run:
    """Run bolsigminus in the directory: input, script, output; raises BolsigError if it fails"""
    if not processes:
        raise BolsigError(f'no electron-impact processes of {target} to run BOLSIG+ on')
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'collisions.txt').write_text(cross_sections(processes, target), encoding='utf-8')
    text = script(settings, 'collisions.txt', target, 'output.dat')
    (directory / 'script.txt').write_text(text, encoding='utf-8')
    try:
        subprocess.run([str(program), 'script.txt'], cwd=directory, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT, check=False)  # noqa: S603  (the installed program)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise BolsigError(f'bolsigminus failed: {e}') from e
    log = (directory / 'bolsiglog.txt').read_text(encoding='utf-8', errors='replace') if (directory / 'bolsiglog.txt').is_file() else ''
    output = directory / 'output.dat'
    if not output.is_file() or 'FINISHED' not in log:
        raise BolsigError('bolsigminus wrote no result' + (f'; its log ends with: {" | ".join(log.strip().splitlines()[-3:])}' if log else ''))
    return Run(output.read_text(encoding='utf-8', errors='replace'), text, log)


# ----------------------------------------------------------------------------------------------------------------------------------
# Output
# ----------------------------------------------------------------------------------------------------------------------------------
@dataclass
class Result:
    version: str
    tables: dict[str, np.ndarray] = field(default_factory=dict)  # quantity as written by BOLSIG+ -> (n, 2): E/N (Td), value


def number(text: str) -> float:
    """A BOLSIG+ (Fortran) number: '0.136000E-04', '1.00000', and three-digit exponents without E: '-0.272970-206'"""
    match = re.fullmatch(r'([-+]?\d*\.?\d*)(?:[Ee]?([-+]\d+))?', text.strip())
    if not match or not match.group(1).strip('+-.'):
        raise ValueError(text)
    return float(match.group(1)) * 10.0 ** int(match.group(2) or 0)


def is_bolsig(text: str) -> bool:
    return text.lstrip().startswith('BOLSIG+ version')


def parse_output(text: str) -> Result:
    """The tables of a BOLSIG+ result in the E/N format ('E/N (Td)<TAB>quantity' and two columns per row)"""
    head = re.match(r'\s*BOLSIG\+ version:\s*(\S+)', text)
    if not head:
        raise BolsigError('not a BOLSIG+ result (first line "BOLSIG+ version: ...")')
    result = Result(version=head.group(1))
    for match in re.finditer(r'^E/N \(Td\)[ \t]*\t(.+?)[ \t]*\n((?:[ \t]*\S+\t\S+[ \t]*\n)+)', text, re.MULTILINE):
        quantity = match.group(1).strip()
        try:
            rows = [[number(cell) for cell in line.split('\t')] for line in match.group(2).strip().splitlines()]
        except ValueError:
            continue
        result.tables.setdefault(quantity, np.array(rows, dtype=float))
    if not any(name in result.tables for name in QUANTITIES.values()):
        raise BolsigError('no transport coefficients in the result (SAVERESULTS format 4, E/N, with transport coefficients)')
    return result


def datasets(result: Result, wanted: Optional[list[str]] = None) -> dict[str, np.ndarray]:
    """PICLas datasets of a result (MOBILITY, DIFFUSION, IONIZATION, ENERGY; or the wanted ones)"""
    return {name: result.tables[quantity] for name, quantity in QUANTITIES.items() if quantity in result.tables and (wanted is None or name in wanted)}

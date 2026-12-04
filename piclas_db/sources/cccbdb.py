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
"""NIST CCCBDB (Computational Chemistry Comparison and Benchmark DataBase, Standard Reference Database 101): the page of the
experimental data of one species, https://cccbdb.nist.gov/exp2x.asp?casno=<CAS number without dashes>&charge=<charge>

An ion has the CAS number of its neutral species (H2 and H2+: 1333740); the charge parameter selects it (H3+: casno=28132481,
charge=1). The index of the species with their CAS numbers: https://cccbdb.nist.gov/inchix.asp. The page is stored unchanged
(provider 'cccbdb', dataset = PICLas name in lower case, e.g. 'ch4', 'h3ion1') and gives per species: the vibrational
fundamentals with their symmetry (whole cm⁻¹ on this page; the degeneracy follows from the symmetry: E, Π ×2; T ×3), the
rotational constants A, B, C (cm⁻¹, the ground state; one B for a linear molecule), the enthalpy of formation at 298.15 K and the
references (squib, citation, DOI), and the point group of the ground state (column "Conformation" next to the state: TD, C2V,
DINFH). Species parameter columns: vib_modes, rot_constants, and from the point group symmetry_number (SymmetryFactor) and linear
(LinearMolec) (species_tables.py).
"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import html
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.extract.web_pages import atoms, degeneracy, piclas_name
# ==================================================================================================================================

URL = 'https://cccbdb.nist.gov/exp2x.asp?casno={casno}&charge={charge}'
RELEASE = 'NIST Computational Chemistry Comparison and Benchmark Database, NIST Standard Reference Database 101, Release 22 (May 2022)'
PAUSE = 1.0  # s between requests: a public service
KNOWN = {  # PICLas name (lower case) -> CAS number, charge (https://cccbdb.nist.gov/inchix.asp)
    'ch2': (2465567, 0),
    'ch3': (2229074, 0),
    'ch4': (74828, 0),
    'co2': (124389, 0),
    'hcn': (74908, 0),
    'h3ion1': (28132481, 1),
}


class CCCBDBError(Exception):
    """CCCBDB page cannot be read or downloaded"""


def is_cccbdb(text: str) -> bool:
    return 'CCCBDB listing of experimental data' in text[:2000] and 'Experimental data for' in text


class Tables(HTMLParser):
    """Every table of a part of a page as rows of (cell text, class) pairs"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[tuple[str, str]]]] = []
        self.cell: Optional[list[str]] = None
        self.cell_class = ''

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        if tag == 'table':
            self.tables.append([])
        elif tag == 'tr' and self.tables:
            self.tables[-1].append([])
        elif tag in ('td', 'th') and self.tables:
            if not self.tables[-1]:
                self.tables[-1].append([])
            self.cell, self.cell_class = [], dict(attrs).get('class') or ''

    def handle_endtag(self, tag: str) -> None:
        if tag in ('td', 'th') and self.cell is not None and self.tables:
            self.tables[-1][-1].append((' '.join(''.join(self.cell).split()), self.cell_class))
            self.cell = None

    def handle_data(self, data: str) -> None:
        if self.cell is not None:
            self.cell.append(data)


def tables_of(part: str) -> list[list[list[tuple[str, str]]]]:
    parser = Tables()
    parser.feed(part)
    return parser.tables


@dataclass
class CCCBDBPage:
    formula: str  # as in the heading, e.g. 'CH4', 'H3+'
    name: str  # e.g. 'Methane'
    state: str  # ground state, e.g. '3B1' (empty: not given)
    point_group: str = ''  # of the ground state as the page writes it ('TD', 'C2V', 'DINFH'; empty: not given)
    modes: list[tuple[str, str, Optional[str], str]] = field(default_factory=list)  # mode, symmetry, fundamental (cm⁻¹), reference
    rotations: list[tuple[list[Optional[str]], str]] = field(default_factory=list)  # [A, B, C] (cm⁻¹), reference
    heat_298: Optional[str] = None  # kJ/mol
    references: dict[str, str] = field(default_factory=dict)  # squib -> citation (DOI)

    @property
    def species(self) -> str:
        return piclas_name(self.formula)

    def vib_modes(self) -> Optional[str]:
        """'3004 606 3161x2 1396x2' (None: no mode or a mode without a fundamental)"""
        if not self.modes or any(value is None for _, _, value, _ in self.modes):
            return None
        return ' '.join(str(value) if degeneracy(symmetry) == 1 else f'{value}x{degeneracy(symmetry)}' for _, symmetry, value, _ in self.modes)

    def rot_constants(self) -> Optional[str]:
        """'9.57789 9.57789 4.74202' of the first row; only B of a non-linear molecule (spherical top): B three times"""
        if not self.rotations:
            return None
        given = [value for value in self.rotations[0][0] if value]
        modes = sum(degeneracy(symmetry) for _, symmetry, _, _ in self.modes)
        if len(given) == 1 and modes == 3 * atoms(self.formula) - 6:
            given = [f'{given[0]}x3']
        return ' '.join(given) or None


def section(text: str, title: str) -> str:
    """The <div class="box" title="..."> part of the page whose title starts with title (empty if missing)"""
    match = re.search(r'<div class="box"[^>]*title="' + re.escape(title) + r'[^"]*"[^>]*>(.*?)(?=<div class="box"|<hr>|<HR>|$)', text, re.DOTALL)
    return match.group(1) if match else ''


def parse_cccbdb(text: str) -> CCCBDBPage:
    """The values of a page of experimental data (exp2x.asp)"""
    heading = re.search(r'<h1>\s*Experimental data for (.*?)</h1>', text, re.DOTALL)
    if not heading:
        raise CCCBDBError('no heading "Experimental data for ..." (not a CCCBDB page of experimental data)')
    title = ' '.join(re.sub(r'<[^>]+>', '', html.unescape(heading.group(1))).split())
    formula, _, name = title.partition(' ')
    page = CCCBDBPage(formula=formula, name=name.strip('() '), state='')
    for table in tables_of(text[: text.find('<div class="box"')] if '<div class="box"' in text else ''):
        if table and table[0] and table[0][0][0] == 'State' and len(table) > 1 and table[1]:
            page.state = table[1][0][0]
            if len(table[0]) > 1 and table[0][1][0] == 'Conformation' and len(table[1]) > 1:
                page.point_group = table[1][1][0]
    for row in (row for table in tables_of(section(text, 'Enthalpy')) for row in table):
        if row and row[0][0].startswith('Hfg(298.15K)') and len(row) > 1:
            page.heat_298 = row[1][0] or None
    for row in (row for table in tables_of(section(text, 'Vibrational')) for row in table):
        if len(row) > 4 and row[0][0].isdigit() and row[1][1] == 'sym':
            fundamental = row[2][0] if re.fullmatch(r'-?\d+(\.\d*)?', row[2][0]) else None
            page.modes.append((row[0][0], row[1][0], fundamental, row[4][0]))
    for table in tables_of(section(text, 'Rotational')):
        if not table or [cell[0] for cell in table[0][:3]] != ['A', 'B', 'C']:
            continue
        for row in table[1:]:
            if len(row) >= 4 and any(re.fullmatch(r'\d+(\.\d*)?', cell[0]) for cell in row[:3]):
                page.rotations.append(([cell[0] if re.fullmatch(r'\d+(\.\d*)?', cell[0]) else None for cell in row[:3]], row[3][0]))
    for row in (row for table in tables_of(text[text.find('id="reftable"') - 30 :] if 'id="reftable"' in text else '') for row in table):
        if len(row) >= 2 and row[0][1] == 'ref':
            page.references[row[0][0]] = row[1][0] + (f' (DOI {row[2][0]})' if len(row) > 2 and row[2][0] else '')
    return page


def download(species: str) -> tuple[str, str]:
    """File name and text of the page of a known species (KNOWN, PICLas name in lower case)"""
    if species.lower() not in KNOWN:
        raise CCCBDBError(f'{species}: CAS number and charge not known to piclas-db ({", ".join(KNOWN)}); find them in https://cccbdb.nist.gov/inchix.asp')
    casno, charge = KNOWN[species.lower()]
    url = URL.format(casno=casno, charge=charge)
    time.sleep(PAUSE)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'piclas-db'}), timeout=60) as response:  # noqa: S310  (fixed https URL)
            text = response.read().decode('utf-8', errors='replace')
    except (urllib.error.URLError, TimeoutError) as e:
        raise CCCBDBError(f'{url}: {e}') from e
    if not is_cccbdb(text):
        raise CCCBDBError(f'{url}: no page of experimental data (CCCBDB changed, or the species is not in the database)')
    page = parse_cccbdb(text)
    if page.species.lower() != species.lower():
        raise CCCBDBError(f'{url}: the page is for {page.formula} ({page.species}), not {species}')
    return f'cccbdb-{species.lower()}-exp.html', text


def point_group_key(point_group: str) -> str:
    """'TD', 'Td', 'D∞h', 'D*h', 'DINFH' -> 'TD', 'DINFH' (upper case, infinity as INF)"""
    return point_group.strip().upper().replace('∞', 'INF').replace('*', 'INF').replace(' ', '')


def is_linear(point_group: str) -> Optional[bool]:
    """Linear molecule: point group C∞v or D∞h (None: no point group)"""
    key = point_group_key(point_group)
    return key in ('CINFV', 'DINFH') if key else None


def symmetry_number(point_group: str) -> Optional[int]:
    """Rotational symmetry number σ of a point group (the number of indistinguishable orientations by proper rotation): C1, Ci,
    Cs, C∞v 1; D∞h 2; Cn, Cnv, Cnh n; Dn, Dnd, Dnh 2n; Sn n/2; T, Td, Th 12; O, Oh 24; I, Ih 60; None: not understood"""
    key = point_group_key(point_group)
    fixed = {'C1': 1, 'CI': 1, 'CS': 1, 'CINFV': 1, 'DINFH': 2, 'T': 12, 'TD': 12, 'TH': 12, 'O': 24, 'OH': 24, 'I': 60, 'IH': 60}
    if key in fixed:
        return fixed[key]
    match = re.fullmatch(r'([CDS])(\d+)([VHD]?)', key)
    if not match or (match.group(1) == 'C' and match.group(3) == 'D') or (match.group(1) == 'S' and match.group(3)):
        return None
    n = int(match.group(2))
    return {'C': n, 'D': 2 * n, 'S': n // 2}[match.group(1)]


def species_values(page: CCCBDBPage) -> tuple[dict[str, str], list[str]]:
    """CSV cells (vib_modes, rot_constants, symmetry_number, linear) of a page and notes on what is missing or was chosen"""
    cells, notes = {}, []
    vib, rot = page.vib_modes(), page.rot_constants()
    if vib:
        cells['vib_modes'] = vib
    elif page.modes:
        notes.append(f'{page.species}: a mode without an experimental fundamental: no vib_modes')
    else:
        notes.append(f'{page.species}: no experimental vibrational fundamentals in CCCBDB')
    if rot:
        cells['rot_constants'] = rot
        if len(page.rotations) > 1:
            notes.append(f'{page.species}: {len(page.rotations)} rows of rotational constants, the first taken ({page.rotations[0][1]})')
    else:
        notes.append(f'{page.species}: no experimental rotational constants in CCCBDB')
    sigma, linear = symmetry_number(page.point_group), is_linear(page.point_group)
    if sigma is not None and linear is not None:
        cells['symmetry_number'], cells['linear'] = str(sigma), str(int(linear))
    else:
        notes.append(f'{page.species}: point group {page.point_group!r} not understood: no SymmetryFactor, LinearMolec' if page.point_group else f'{page.species}: no point group on the page')
    return cells, notes

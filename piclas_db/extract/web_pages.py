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
"""Species values from web pages saved as PDF (browser: Print -> Save as PDF), read from the text of the PDF:

* NIST CCCBDB, experimental vibrational frequencies (expvibs1x.asp): column "Fundamental" per mode; the degeneracy follows from the
  symmetry (E, Π: 2; T, F: 3) -> vib_modes
* NIST CCCBDB, experimental rotational constants (exprot1x.asp): A, B, C per row -> rot_constants (the first row of a formula)
* NIST-JANAF tables (janaf.nist.gov/tables/*.html): delta-f H at 298.15 K -> dfH_298 (neutral) or dfH_298_electron (ions, thermal
  electron convention of JANAF)

The result is a reading by piclas-db: it is compared with a reading by hand (literature compare), as a second reading would be.
Words of a page come with their positions (pdfplumber): a subscript (CH₂, A₁) is a word of its own, slightly lower, and is joined to
the word it follows; numbers belong to the column whose header they lie under.
"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import operator
import pathlib
import re
from dataclasses import dataclass, field
from typing import Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.extract.vector import require_pdfplumber
# ==================================================================================================================================

NUMBER = re.compile(r'^-?\d+(?:\.\d*)?$')


@dataclass
class Token:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float

    @property
    def center(self) -> float:
        return 0.5 * (self.x0 + self.x1)


def rows_of(words: list[dict]) -> list[list[Token]]:
    """Words grouped into lines (a word whose middle lies within the height of the line's first word), sorted from left to right;
    a sub- or superscript is joined to the word before it (CH + 2 -> CH2, A + 1 -> A1)"""
    lines: list[list[Token]] = []
    for word in sorted(words, key=operator.itemgetter('top', 'x0')):
        token = Token(str(word['text']), float(word['x0']), float(word['x1']), float(word['top']), float(word['bottom']))
        middle = 0.5 * (token.top + token.bottom)
        for line in lines:
            if line[0].top <= middle <= line[0].bottom or token.top <= 0.5 * (line[0].top + line[0].bottom) <= token.bottom:
                line.append(token)
                break
        else:
            lines.append([token])
    result = []
    for line in sorted(lines, key=lambda item: item[0].top):
        merged: list[Token] = []
        for token in sorted(line, key=lambda item: item.x0):
            if merged and token.x0 - merged[-1].x1 < 1.5 and abs(token.top - merged[-1].top) > 1.0:  # touching, other height: sub/superscript
                merged[-1] = Token(merged[-1].text + token.text, merged[-1].x0, token.x1, merged[-1].top, merged[-1].bottom)
            else:
                merged.append(token)
        result.append(merged)
    return result


def degeneracy(symmetry: str) -> int:
    """Degeneracy of a vibrational mode from its symmetry label: E, Π: 2; T, F: 3; A, B, Σ: 1"""
    first = symmetry.strip()[:1].upper()
    return 2 if first in ('E', 'Π') or symmetry.lower().startswith('pi') else 3 if first in ('T', 'F') else 1


def piclas_name(formula: str) -> str:
    """'CH2' -> CH2, 'H3+' -> H3Ion1, 'Fe1+(g)' -> FeIon1, 'C1O2(g)' -> CO2 (JANAF writes every count)"""
    text = formula.strip().removesuffix('(g)')
    charge = text.count('+')
    body = re.sub(r'(?<=[A-Za-z])1(?!\d)', '', text.replace('+', ''))
    return f'{body}Ion{charge}' if charge else body


def atoms(formula: str) -> int:
    """Number of atoms of a formula: CH4 -> 5, H3+ -> 3"""
    return sum(int(count or 1) for _, count in re.findall(r'([A-Z][a-z]?)(\d*)', formula))


@dataclass
class Molecule:
    formula: str
    modes: list[tuple[str, str, Optional[str]]] = field(default_factory=list)  # mode number, symmetry, fundamental (None: none)
    vib_page: Optional[int] = None
    rotations: list[tuple[list[Optional[str]], str]] = field(default_factory=list)  # [A, B, C], squib
    rot_page: Optional[int] = None


@dataclass
class Heat:
    formula: str
    value: str  # kJ/mol as printed
    page: int


def header_columns(line: list[Token], names: list[str]) -> dict[str, Token]:
    return {token.text: token for token in line if token.text in names}


def read_vibrations(lines: list[list[Token]], molecule: Molecule) -> None:
    columns: dict[str, Token] = {}
    for line in lines:
        texts = [token.text for token in line]
        if 'Fundamental' in texts:
            columns = header_columns(line, ['Fundamental', 'Harmonic', 'Reference'])
            continue
        if texts and texts[0] == 'References':
            break
        if not columns or not texts or not texts[0].isdigit():
            continue
        fundamental_column = columns['Fundamental']
        limit = columns['Harmonic'].x0 if 'Harmonic' in columns else fundamental_column.x1 + 20
        values = [token.text for token in line if NUMBER.match(token.text) and fundamental_column.x0 - 40 <= token.x0 and token.x1 <= limit + 1]
        symmetry = line[1].text if len(line) > 1 and not NUMBER.match(line[1].text) else ''
        molecule.modes.append((texts[0], symmetry, values[0] if values else None))


def read_rotations(lines: list[list[Token]], molecules: dict[str, Molecule], page: int) -> None:
    columns: dict[str, Token] = {}
    for line in lines:
        texts = [token.text for token in line]
        if 'Species' in texts and 'squib' in texts:
            columns = header_columns(line, ['A', 'B', 'C', 'squib'])
            continue
        if texts and texts[0] == 'References':
            break
        if not columns or len(line) < 3 or not any(NUMBER.match(text) for text in texts):
            continue
        constants: list[Optional[str]] = [None, None, None]
        for token in line:
            if NUMBER.match(token.text) and token.x1 < columns['squib'].x0:
                nearest = min(range(3), key=lambda index: abs(columns['ABC'[index]].center - token.center))
                constants[nearest] = token.text
        squib = next((token.text for token in line if re.match(r'\d{4}\w', token.text) and token.x0 >= columns['squib'].x0 - 40), '')
        molecule = molecules.setdefault(piclas_name(texts[0]), Molecule(texts[0]))
        molecule.rotations.append((constants, squib))
        molecule.rot_page = molecule.rot_page or page


def read_pages(path: pathlib.Path) -> tuple[dict[str, Molecule], list[Heat]]:
    """Every CCCBDB and NIST-JANAF page of a PDF (other pages are skipped)"""
    pdfplumber = require_pdfplumber()
    molecules: dict[str, Molecule] = {}
    heats: list[Heat] = []
    with pdfplumber.open(path) as pdf:
        for number, page in enumerate(pdf.pages, start=1):
            lines = rows_of(page.extract_words())
            text = page.extract_text() or ''
            title = next((line for line in lines if [token.text for token in line[:5]] == ['Listing', 'of', 'experimental', 'vibrational', 'data']), None)
            if title is not None:
                formula = title[6].text if len(title) > 6 else '?'
                molecule = molecules.setdefault(piclas_name(formula), Molecule(formula))
                molecule.vib_page = number
                read_vibrations(lines, molecule)
            elif 'Experimental rotational constants' in text:
                read_rotations(lines, molecules, number)
            elif 'delta-f H' in text:
                header = text.splitlines()[0] if text else ''
                formula = header.split()[-1] if header.split() else '?'
                row = next((line.split() for line in text.splitlines() if line.split()[:1] == ['298.15']), None)
                if row and len(row) > 5:
                    heats.append(Heat(formula, row[5], number))
    return molecules, heats


def fill_rows(path: pathlib.Path, columns: list[str]) -> tuple[list[list[str]], list[str]]:
    """CSV rows (row, species, columns ...) read from the pages, and notes on what was chosen or is missing"""
    molecules, heats = read_pages(path)
    rows, notes = [], []
    if {'vib_modes', 'rot_constants'} & set(columns):
        for name, molecule in molecules.items():
            cells = {}
            if molecule.modes:
                if any(value is None for _, _, value in molecule.modes):
                    missing = ', '.join(mode for mode, _, value in molecule.modes if value is None)
                    notes.append(f'{name}: mode(s) {missing} without a fundamental: vib_modes left empty')
                else:
                    cells['vib_modes'] = ' '.join(value if degeneracy(symmetry) == 1 else f'{value}x{degeneracy(symmetry)}' for _, symmetry, value in molecule.modes if value)
                    degenerate = [f'{mode} ({symmetry}: x{degeneracy(symmetry)})' for mode, symmetry, _ in molecule.modes if degeneracy(symmetry) > 1]
                    if degenerate:
                        notes.append(f'{name}: degenerate modes from the symmetry: {", ".join(degenerate)}')
            if molecule.rotations:
                constants, squib = molecule.rotations[0]
                given = [value for value in constants if value]
                modes = sum(degeneracy(symmetry) for _, symmetry, _ in molecule.modes)
                if len(given) == 1 and modes == 3 * atoms(molecule.formula) - 6:  # only B of a non-linear molecule: a spherical top
                    given = [f'{given[0]}x3']
                    notes.append(f'{name}: only B printed, {modes} modes = 3N-6 (not linear): a spherical top, B taken three times (PICLas needs A, B, C)')
                cells['rot_constants'] = ' '.join(given)
                if len(molecule.rotations) > 1:
                    others = ', '.join(other for _, other in molecule.rotations[1:])
                    notes.append(f'{name}: {len(molecule.rotations)} rows of rotational constants, the first taken ({squib}; not {others}): check that it is the ground state')
            pages = '/'.join(str(page) for page in (molecule.vib_page, molecule.rot_page) if page)
            rows.append([f'{molecule.formula} p.{pages}', name, *(cells.get(column, '') for column in columns)])
    if {'dfH_298', 'dfH_298_electron'} & set(columns):
        for heat in heats:
            name = piclas_name(heat.formula)
            column = 'dfH_298_electron' if 'Ion' in name else 'dfH_298'
            if column not in columns:
                notes.append(f'{name}: column {column} missing in the template (an ion of NIST-JANAF: thermal electron convention)')
                continue
            rows.append([f'{heat.formula} p.{heat.page}', name, *(heat.value if item == column else '' for item in columns)])
    return rows, notes

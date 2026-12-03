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
"""Species parameter tables of papers: values per species (row) for PICLas species attributes (columns), e.g. the VHS diameters of
Bird 1994, Table A2 (dref at Tref = 273 K) or the viscosity indices of Table A1 (column viscosity_index, PICLas's omega = index − 0.5). The CSV has the columns row, species (PICLas
name) and one column per attribute; the record gives the unit of each column and constants that hold for every row (Tref)."""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import csv
import io
import re
from dataclasses import dataclass, field
from typing import Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.store import Store, StoreEntry
# ==================================================================================================================================

LENGTH_UNITS = {'m': 1.0, 'cm': 1.0e-2, 'nm': 1.0e-9, 'a': 1.0e-10, 'å': 1.0e-10, 'angstrom': 1.0e-10, 'pm': 1.0e-12}
ATTRIBUTES = {  # PICLas attribute -> (unit kind, SI unit); dimensionless attributes have no unit
    'dref': ('length', 'm'),
    'Tref': ('temperature', 'K'),
    'omega': ('dimensionless', ''),
    'alpha': ('dimensionless', ''),
    'viscosity_index': ('dimensionless', ''),  # Bird's omega (mu ~ T^omega): PICLas's omega is viscosity_index - 0.5
}
CONVERTED = {'viscosity_index': ('omega', -0.5)}  # table column -> (PICLas attribute, offset)
RELATIVE_TOLERANCE = 5.0e-3  # a printed value with 3 digits (4.17) against a converted one


class SpeciesTableError(Exception):
    """Invalid species parameter table"""


@dataclass
class SpeciesRow:
    row: str
    species: str
    values: dict[str, float] = field(default_factory=dict)  # attribute -> value as printed (unit of the record)


def species_record(attributes: list[str], constants: dict[str, float]) -> dict:
    """Parts of an extraction record for a species parameter table (literature template --species-parameters)"""
    units = {'length': '1e-10 m', 'temperature': 'K', 'dimensionless': None}
    return {
        'species_table': True,
        'columns': {name: {'unit': units[ATTRIBUTES[name][0]]} for name in attributes},
        'constants': constants,
        'quantity': {'description': 'species parameters (one row per species, PICLas names)'},
    }


def factor(attribute: str, unit: Optional[str]) -> float:
    """Factor from the printed unit to the SI unit of the attribute: '1e-10 m' -> 1e-10"""
    kind = ATTRIBUTES[attribute][0]
    if kind == 'dimensionless':
        return 1.0
    if kind == 'temperature':
        if (unit or 'K').strip() != 'K':
            raise SpeciesTableError(f'{attribute}: unit {unit!r} (only K)')
        return 1.0
    cleaned = (unit or '').strip().lower().replace('×', ' ').replace('x10', '1e').replace('10^', '1e')
    match = re.fullmatch(r'([-+]?\d*\.?\d+(?:e[-+]?\d+)?)?\s*\*?\s*(\S+)', cleaned)
    if not match or match.group(2) not in LENGTH_UNITS:
        raise SpeciesTableError(f'{attribute}: unknown unit {unit!r} (e.g. "1e-10 m", "A", "nm")')
    return (float(match.group(1)) if match.group(1) else 1.0) * LENGTH_UNITS[match.group(2)]


def read_species_table(text: str) -> list[SpeciesRow]:
    """Rows of the CSV (row, species, attributes ...); empty cells are values the paper does not give"""
    reader = csv.reader(line for line in io.StringIO(text) if line.strip() and not line.lstrip().startswith('#'))
    try:
        header = [cell.strip() for cell in next(reader)]
    except StopIteration as e:
        raise SpeciesTableError('empty table') from e
    if header[:2] != ['row', 'species']:
        raise SpeciesTableError(f'header must start with "row,species", got {",".join(header[:2])}')
    unknown = [name for name in header[2:] if name not in ATTRIBUTES]
    if unknown or len(header) < 3:
        raise SpeciesTableError(f'columns after row,species: PICLas attributes ({", ".join(ATTRIBUTES)}), got {", ".join(unknown) or "none"}')
    rows = []
    for number, cells in enumerate(reader, start=2):
        cells = [cell.strip() for cell in cells] + [''] * (len(header) - len(cells))  # noqa: PLW2901
        values = {}
        for name, cell in zip(header[2:], cells[2:], strict=False):
            if not cell:
                continue
            try:
                values[name] = float(cell)
            except ValueError as e:
                raise SpeciesTableError(f'line {number}: {name} {cell!r} is not a number') from e
        rows.append(SpeciesRow(cells[0] or str(number - 1), cells[1], values))
    return rows


def validate_species_table(record: dict, rows: list[SpeciesRow]) -> list[str]:
    """Problems of a species parameter table: units, species names, duplicates"""
    from piclas_db.common.names import name_problems  # noqa: PLC0415

    problems = []
    columns = record.get('columns') or {}
    for name in sorted({name for row in rows for name in row.values}):
        try:
            factor(name, (columns.get(name) or {}).get('unit'))
        except SpeciesTableError as e:
            problems.append(str(e))
    for name, value in (record.get('constants') or {}).items():
        if name not in ATTRIBUTES:
            problems.append(f'constant {name}: not a PICLas attribute ({", ".join(ATTRIBUTES)})')
        elif not isinstance(value, (int, float)):
            problems.append(f'constant {name}: {value!r} is not a number')
    names = [row.species for row in rows]
    problems += name_problems(names, 'species')
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        problems.append(f'species twice: {", ".join(duplicates)}')
    if not rows:
        problems.append('no rows')
    return problems


def si_values(record: dict, row: SpeciesRow) -> dict[str, float]:
    """The attributes of a row in SI units, with the constants of the record (e.g. Tref = 273 K)"""
    columns = record.get('columns') or {}
    values = {}
    for name, value in row.values.items():
        converted = value * factor(name, (columns.get(name) or {}).get('unit'))
        target, offset = CONVERTED.get(name, (name, 0.0))
        values[target] = converted + offset  # Bird's viscosity index 0.74 -> PICLas omega 0.24
    constants = {}
    for name, value in (record.get('constants') or {}).items():  # a constant may be a converted column too (Bird 1987: viscosity index 0.7)
        target, offset = CONVERTED.get(str(name), (str(name), 0.0))
        constants[target] = float(value) + offset
    return {**constants, **values}


@dataclass
class StoredTable:
    entry: StoreEntry
    record: dict
    rows: list[SpeciesRow]

    @property
    def name(self) -> str:
        return str(self.entry.meta.get('dataset'))

    def citation(self, row: SpeciesRow) -> str:
        source = self.record.get('source') or {}
        table = f', Table {source["table"]}' if source.get('table') else ''
        return f'{source.get("reference") or self.name}{table}, row {row.row}'


def stored_species_tables(store: Store) -> list[StoredTable]:
    """All species parameter tables in the store (reviewed or not)"""
    from piclas_db.literature import extractions  # noqa: PLC0415

    tables = []
    for entry in extractions(store):
        record = entry.meta.get('extraction') or {}
        if record.get('species_table'):
            tables.append(StoredTable(entry, record, read_species_table(entry.path.read_text(encoding='utf-8'))))
    return tables


@dataclass
class SpeciesCheck:
    species: str
    attribute: str
    value: float  # in the database
    status: str  # match, differs
    table: str
    row: str
    expected: float


def explain_species(species: dict, tables: list[StoredTable]) -> list[SpeciesCheck]:
    """Every species attribute of a database that a stored table gives, compared with each table (match within 0.5 %)"""
    checks = []
    for table in tables:
        for row in table.rows:
            if row.species not in species:
                continue
            attributes = species[row.species].attributes
            for name, expected in si_values(table.record, row).items():
                if name not in attributes:
                    continue
                value = float(attributes[name])
                status = 'match' if abs(value - expected) <= RELATIVE_TOLERANCE * abs(expected) else 'differs'
                checks.append(SpeciesCheck(row.species, name, value, status, table.name.removeprefix('literature/'), row.row, expected))
    return checks


SCALES = {'dref': (1.0e-10, '10⁻¹⁰ m')}  # attribute -> (factor, unit) of the terminal columns: 4.17 instead of 4.17e-10


def label(table: StoredTable, tables: list[StoredTable]) -> str:
    """Short column label of a table: its table number (A2); with the year if the number has no letter or two references have it
    (1987 1)"""
    number = str((table.record.get('source') or {}).get('table') or table.name.rsplit('/', 1)[-1])
    clashing = [other for other in tables if str((other.record.get('source') or {}).get('table') or '') == number]
    year = re.search(r'(\d{4})', table.name)
    return f'{year.group(1)} {number}' if year and (len(clashing) > 1 or not re.search(r'[A-Za-z]', number)) else number


TEMPERATURE_DEPENDENT = ('dref',)  # a VHS diameter holds at its Tref: compared with a table at another Tref, it differs anyway


def other_tref(check: SpeciesCheck, checks: list[SpeciesCheck]) -> bool:
    """A differing diameter whose table has another Tref than the database (not comparable, shown as ~ instead of ✗)"""
    if check.status != 'differs' or check.attribute not in TEMPERATURE_DEPENDENT:
        return False
    return any(other.attribute == 'Tref' and other.status == 'differs' and other.species == check.species and other.table == check.table for other in checks)


def unit_of(name: str) -> str:
    return SCALES.get(name, (1.0, ATTRIBUTES[name][1]))[1]


def species_matrix(checks: list[SpeciesCheck], species: list[str], groups: list[tuple[str, list[str]]], labels: dict[str, str], width: Optional[int]) -> list[str]:
    """One bordered table: a row per species, per attribute the h5 value and a column per table (✓ or ✗ with the table's value)"""
    from piclas_db.common.table import Row, render, use_color  # noqa: PLC0415

    headers, joined, right = ['Species'], [], []
    for name, keys in groups:
        right.append(len(headers))
        headers.append(name)
        for key in keys:
            joined.append(len(headers) - 1)
            right.append(len(headers))
            headers.append(labels[key])

    def number(name: str, value: float) -> str:
        return f'{value / SCALES.get(name, (1.0, ""))[0]:.4g}'

    rows = []
    for species_name in species:
        found = [check for check in checks if check.species == species_name and any(check.attribute == name for name, _ in groups)]
        if not found:
            continue
        cells: list[str] = [species_name]
        colors: list[Optional[str]] = ['cyan']
        for name, keys in groups:
            mine = [check for check in found if check.attribute == name]
            cells.append(number(name, mine[0].value) if mine else '')
            colors.append('value' if mine else None)
            for key in keys:
                check = next((check for check in mine if check.table == key), None)
                if check is None:
                    cells.append('')
                    colors.append(None)
                elif check.status == 'match':
                    cells.append('✓')
                    colors.append('green')
                else:
                    unclear = other_tref(check, checks)
                    cells.append(f'{"~" if unclear else "✗"} {number(name, check.expected)}')
                    colors.append('dim' if unclear else 'red')
        rows.append(Row(cells, colors))
    return render(headers, rows, width=width, shrinkable=[], align_right=tuple(right), color=use_color(), joined=tuple(joined)) if rows else []


def terminal(checks: list[SpeciesCheck], species: list[str], tables: list[StoredTable], width: Optional[int] = None) -> list[str]:
    """/Species for the terminal: one row per species; per attribute the h5 value and one column per table that gives it:
    ✓ (the same within 0.5 %) or ✗ with the value of the table; attributes that do not fit beside each other go into a second
    table below; a legend names the tables"""
    from piclas_db.common.style import styled  # noqa: PLC0415
    from piclas_db.common.table import paint, use_color  # noqa: PLC0415

    labels = {table.name.removeprefix('literature/'): label(table, tables) for table in tables}
    attributes = [name for name in ['dref', 'Tref', 'omega', 'alpha'] if any(check.attribute == name for check in checks)]
    groups = [(name, [key for key in labels if any(check.attribute == name and check.table == key for check in checks)]) for name in attributes]
    if not groups:
        return []
    limit = width or 10**6
    chunks: list[list[tuple[str, list[str]]]] = [[]]
    for group in groups:  # greedy: an attribute joins the current table if it still fits the width
        trial = species_matrix(checks, species, [*chunks[-1], group], labels, 10**6)
        if chunks[-1] and max(len(re.sub(r'\033\[[0-9;]*m', '', line)) for line in trial) > limit:
            chunks.append([])
        chunks[-1].append(group)
    lines = [line for chunk in chunks for line in species_matrix(checks, species, chunk, labels, width)]
    legend = ', '.join(f'{label_} = {key.split("/")[0]} ({key.split("/")[-1]})' for key, label_ in labels.items() if any(key in keys for _, keys in groups))
    units = ', '.join(f'{name} [{unit_of(name)}]' for name in attributes if unit_of(name))
    paint_ = lambda text, color: paint(text, color, use_color())  # noqa: E731
    lines.extend(
        [
            f'{styled("Legend", "heading")}  {paint_("N2", "cyan")} species, {paint_("4.07", "value")} value in the h5 file ({units})',
            f'        {paint_("✓", "green")} the same in the table (within 0.5 %)   {paint_("✗ 4.17", "red")} differs: the value of the table   {paint_("~ 4.17", "dim")} a table at another Tref: not comparable',
            f'{styled("Tables", "heading")}  {legend}',
        ]
    )
    return lines


def summary(checks: list[SpeciesCheck], species: list[str]) -> str:
    covered = {check.species for check in checks}
    differs = sum(check.status == 'differs' for check in checks)
    unclear = sum(other_tref(check, checks) for check in checks)
    text = f'{len(species)} species, {len(covered)} with values in species tables: {len(checks) - differs} match, {differs - unclear} differ'
    return text + (f', {unclear} at another Tref' if unclear else '')

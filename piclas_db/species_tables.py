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
import decimal
import io
import math
import re
from dataclasses import dataclass, field
from collections.abc import Callable
from typing import Optional, Union

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import numpy as np

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.store import Store, StoreEntry
# ==================================================================================================================================

LENGTH_UNITS = {'m': 1.0, 'cm': 1.0e-2, 'nm': 1.0e-9, 'a': 1.0e-10, 'å': 1.0e-10, 'angstrom': 1.0e-10, 'pm': 1.0e-12}
WAVENUMBER_UNITS = {'cm-1': 100.0, 'cm^-1': 100.0, '1/cm': 100.0, 'm-1': 1.0, 'm^-1': 1.0, '1/m': 1.0}  # -> 1/m
ENERGY_UNITS = {'ev': 1.0, 'cm-1': 1.239841984e-4, 'cm^-1': 1.239841984e-4, 'kj/mol': 1.036427230e-2, 'kcal/mol': 4.336410e-2}  # -> eV
MOLAR_ENERGY_UNITS = {'kj/mol': 1.0, 'kcal/mol': 4.184, 'j/mol': 1.0e-3}  # -> kJ/mol
HC_K = 1.438776877e-2  # second radiation constant h c / k in m K (CODATA 2018): characteristic temperature = wavenumber (1/m) * HC_K
H_8PI2C = 2.799275e-44  # h / (8 pi^2 c) in kg m: moment of inertia = H_8PI2C / rotational constant (1/m)
GAS_CONSTANT = 8.314462618e-3  # kJ/(mol K)
ELECTRON_ENTHALPY_298 = 2.5 * 298.15  # H(298.15 K) - H(0) of the electron gas in K (5/2 R T / R): thermal electron -> ion convention
ATTRIBUTES = {  # table column -> (unit kind, SI unit of the column); dimensionless columns have no unit
    'dref': ('length', 'm'),
    'Tref': ('temperature', 'K'),
    'omega': ('dimensionless', ''),
    'alpha': ('dimensionless', ''),  # PICLas: alphaVSS
    'viscosity_index': ('dimensionless', ''),  # Bird's omega (mu ~ T^omega): PICLas's omega is viscosity_index - 0.5
    'omega_e': ('wavenumber', '1/m'),  # vibrational constant (Huber & Herzberg 1979: ωe in cm⁻¹) -> CharaTempVib = ωe h c / k
    'B_e': ('wavenumber', '1/m'),  # rotational constant (Be in cm⁻¹) -> CharaTempRot = Be h c / k
    'D0': ('energy', 'eV'),  # dissociation energy from the lowest level (D0⁰) -> Ediss_eV
    'vib_modes': ('wavenumber', '1/m'),  # several values: fundamentals of a polyatomic molecule (CCCBDB, cm⁻¹; 1534x2 = degenerate)
    'rot_constants': ('wavenumber', '1/m'),  # several values: rotational constants A B C (one B for linear molecules)
    'dfH_298': ('molar_energy', 'kJ/mol'),  # enthalpy of formation at 298.15 K, ion convention (as ATcT) -> HeatOfFormation_K
    'dfH_298_electron': ('molar_energy', 'kJ/mol'),  # the same in the thermal electron convention (NIST-JANAF ions)
    'symmetry_number': ('dimensionless', ''),  # rotational symmetry number σ of the point group (CCCBDB) -> SymmetryFactor
    'linear': ('dimensionless', ''),  # 1: linear molecule (point group C∞v, D∞h) -> LinearMolec
}
LIST_COLUMNS = ('vib_modes', 'rot_constants')  # cells with several numbers separated by spaces, 'value x n' for n equal ones
ORDER = ['dref', 'Tref', 'omega', 'alphaVSS', 'CharaTempVib', 'CharaTempRot', 'MomentOfInertia', 'Ediss_eV', 'HeatOfFormation_K', 'SymmetryFactor', 'LinearMolec']  # in the terminal
Value = Union[float, list[float]]


def charge_of(species: str) -> int:
    """Charge from the PICLas name: NIon1 -> 1, XeIon5 -> 5, N2 -> 0"""
    match = re.search(r'Ion(\d+)$', species)
    return int(match.group(1)) if match else 0


CONVERSIONS: dict[str, list[tuple[str, Callable[[float, str], float]]]] = {  # column -> PICLas attributes and f(SI value, species)
    'viscosity_index': [('omega', lambda value, _: value - 0.5)],
    'alpha': [('alphaVSS', lambda value, _: value)],
    'omega_e': [('CharaTempVib', lambda value, _: value * HC_K)],
    'B_e': [('CharaTempRot', lambda value, _: value * HC_K), ('MomentOfInertia', lambda value, _: H_8PI2C / value)],  # PICLas: CharaTRot = h²/(8π² I k)
    'D0': [('Ediss_eV', lambda value, _: value)],
    'vib_modes': [('CharaTempVib', lambda value, _: value * HC_K)],
    'rot_constants': [('CharaTempRot', lambda value, _: value * HC_K), ('MomentOfInertia', lambda value, _: H_8PI2C / value)],
    'dfH_298': [('HeatOfFormation_K', lambda value, _: value / GAS_CONSTANT)],
    'dfH_298_electron': [('HeatOfFormation_K', lambda value, species: value / GAS_CONSTANT - ELECTRON_ENTHALPY_298 * charge_of(species))],
    'symmetry_number': [('SymmetryFactor', lambda value, _: round(value))],  # integer attributes of PICLas
    'linear': [('LinearMolec', lambda value, _: round(value))],
}


def targets(column: str) -> list[str]:
    """PICLas attributes of a table column: viscosity_index -> omega, rot_constants -> CharaTempRot, MomentOfInertia"""
    return [name for name, _ in CONVERSIONS.get(column, [(column, lambda value, _: value)])]


def convert(column: str, value: Value, species: str = '') -> dict[str, Value]:
    """The PICLas attributes of a column value in SI units (lists element by element)"""
    result: dict[str, Value] = {}
    for name, function in CONVERSIONS.get(column, [(column, lambda value, _: value)]):
        result[name] = [function(item, species) for item in value] if isinstance(value, list) else function(value, species)
    return result


def as_value(stored: object) -> Optional[Value]:
    """A value of an h5 attribute as a number or a list of numbers (None: not numeric)"""
    try:
        array = np.asarray(stored, dtype=float).ravel()
    except (TypeError, ValueError):
        return None
    if array.size == 0:
        return None
    return float(array[0]) if array.size == 1 else [float(item) for item in array]


def number_text(value: float) -> str:
    """4 significant digits; large numbers without exponent (49970 instead of 4.997e+04), small ones with (5.247e-47)"""
    text = f'{value:.4g}'
    return f'{value:.0f}' if 'e+' in text else text


def formatted(value: Value, scale: float = 1.0) -> str:
    """4.17, or the values of a list with degenerate ones counted: '4195 2206×2 4342×3'"""
    if not isinstance(value, list):
        return number_text(value / scale)
    parts: list[list] = []
    for item in value:
        text = number_text(item / scale)
        if parts and parts[-1][0] == text:
            parts[-1][1] += 1
        else:
            parts.append([text, 1])
    return ' '.join(text if count == 1 else f'{text}×{count}' for text, count in parts)


RELATIVE_TOLERANCE = 1.0e-3  # converted values (cm⁻¹ -> K, kJ/mol -> K); 0.5 % let 4.17 match 4.19 (Bird 1994, CO)


class SpeciesTableError(Exception):
    """Invalid species parameter table"""


@dataclass
class SpeciesRow:
    row: str
    species: str
    values: dict[str, Value] = field(default_factory=dict)  # column -> value(s) as printed (unit of the record)


def species_record(attributes: list[str], constants: dict[str, float]) -> dict:
    """Parts of an extraction record for a species parameter table (literature template --species-parameters)"""
    units = {'length': '1e-10 m', 'temperature': 'K', 'dimensionless': None, 'wavenumber': 'cm-1', 'energy': 'eV', 'molar_energy': 'kJ/mol'}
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
    if kind in ('wavenumber', 'energy', 'molar_energy'):
        units = {'wavenumber': WAVENUMBER_UNITS, 'energy': ENERGY_UNITS, 'molar_energy': MOLAR_ENERGY_UNITS}[kind]
        key = (unit or {'wavenumber': 'cm-1', 'energy': 'eV', 'molar_energy': 'kJ/mol'}[kind]).strip().lower().replace('⁻¹', '-1').replace(' ', '')  # no unit: as the template writes it
        if key not in units:
            raise SpeciesTableError(f'{attribute}: unknown unit {unit!r} ({", ".join(units)})')
        return units[key]
    if kind == 'temperature':
        if (unit or 'K').strip() != 'K':
            raise SpeciesTableError(f'{attribute}: unit {unit!r} (only K)')
        return 1.0
    cleaned = (unit or '').strip().lower().replace('×', ' ').replace('x10', '1e').replace('10^', '1e')
    match = re.fullmatch(r'([-+]?\d*\.?\d+(?:e[-+]?\d+)?)?\s*\*?\s*(\S+)', cleaned)
    if not match or match.group(2) not in LENGTH_UNITS:
        raise SpeciesTableError(f'{attribute}: unknown unit {unit!r} (e.g. "1e-10 m", "A", "nm")')
    return (float(match.group(1)) if match.group(1) else 1.0) * LENGTH_UNITS[match.group(2)]


def numbers_of(cell: str) -> list[float]:
    """'2917 1534x2 3019x3' -> [2917, 1534, 1534, 3019, 3019, 3019] (also '1534*2', separators space, ';' or '/')"""
    numbers = []
    for token in re.split(r'[\s;/]+', cell.strip()):
        value, _, count = token.replace('*', 'x').replace('×', 'x').partition('x')
        numbers += [float(value)] * (int(count) if count else 1)
    if not numbers:
        raise ValueError(cell)
    return numbers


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
        values: dict[str, Value] = {}
        for name, cell in zip(header[2:], cells[2:], strict=False):
            if not cell:
                continue
            try:
                values[name] = numbers_of(cell) if name in LIST_COLUMNS else float(cell)
            except ValueError as e:
                raise SpeciesTableError(f'line {number}: {name} {cell!r} is not a number' + (' (or numbers separated by spaces, 1534x2 for two equal ones)' if name in LIST_COLUMNS else '')) from e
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


def si_values(record: dict, row: SpeciesRow) -> dict[str, Value]:
    """The PICLas attributes of a row in SI units, with the constants of the record (e.g. Tref = 273 K)"""
    columns = record.get('columns') or {}
    values: dict[str, Value] = {}
    for name, value in row.values.items():
        scale = factor(name, (columns.get(name) or {}).get('unit'))
        values.update(convert(name, [item * scale for item in value] if isinstance(value, list) else value * scale, row.species))
    constants: dict[str, Value] = {}
    for name, value in (record.get('constants') or {}).items():  # a constant may be a converted column too (Bird 1987: viscosity index 0.7)
        constants.update(convert(str(name), float(value), row.species))
    return {**constants, **values}


@dataclass
class StoredTable:
    entry: StoreEntry
    record: dict
    rows: list[SpeciesRow]

    label: str = ''  # name of a table made of several store files (cccbdb/experimental); default: the dataset of the entry

    @property
    def name(self) -> str:
        return self.label or str(self.entry.meta.get('dataset'))

    def source_of(self, row: SpeciesRow) -> str:
        """Recipe source of a row: literature/<paper>/<table>, cccbdb/<species> (one page per species), nist-janaf/<table>"""
        if self.label == 'cccbdb/experimental':
            return f'cccbdb/{row.species.lower()}'
        if self.label == 'nist-janaf/tables':
            return f'nist-janaf/{row.row.lower()}'
        return f'literature/{self.name}'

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
    for provider, label in DATABASES.items():
        pages = [entry for entry in store.entries() if entry.meta.get('provider') == provider]
        if pages:
            record, rows = database_table(provider, pages)
            tables.append(StoredTable(pages[0], record, rows, label=label))
    return tables


DATABASES = {'cccbdb': 'cccbdb/experimental', 'nist-janaf': 'nist-janaf/tables'}  # providers of species pages -> table in explain


def database_table(provider: str, entries: list[StoreEntry]) -> tuple[dict, list[SpeciesRow]]:
    """Pages of a database in the store (CCCBDB, NIST-JANAF) as one species table"""
    if provider == 'cccbdb':
        return cccbdb_table(entries)
    from piclas_db.sources.janaf import REFERENCE, parse_janaf  # noqa: PLC0415

    rows = []
    for entry in sorted(entries, key=lambda item: str(item.meta.get('dataset'))):
        table = parse_janaf(entry.path.read_text(encoding='utf-8'))
        rows.append(SpeciesRow(str(entry.meta.get('table') or entry.meta.get('dataset')), table.species, {table.column: float(table.heat_298)}))
    return {'columns': {'dfH_298': {'unit': 'kJ/mol'}, 'dfH_298_electron': {'unit': 'kJ/mol'}}, 'constants': {}, 'source': {'reference': f'{REFERENCE}, delta-f H at 298.15 K'}}, rows


def cccbdb_table(entries: list[StoreEntry]) -> tuple[dict, list[SpeciesRow]]:
    """NIST CCCBDB pages in the store as one species table (one row per species: vib_modes, rot_constants in cm⁻¹); the newest
    page of a species"""
    from piclas_db.sources.cccbdb import RELEASE, parse_cccbdb, species_values  # noqa: PLC0415

    newest: dict[str, StoreEntry] = {}
    for entry in sorted(entries, key=lambda item: str(item.meta.get('retrieved') or '')):
        newest[str(entry.meta.get('dataset'))] = entry
    rows = []
    for entry in newest.values():
        page = parse_cccbdb(entry.path.read_text(encoding='utf-8'))
        cells, _ = species_values(page)
        text = ','.join(['row', 'species', *cells]) + '\n' + ','.join([f'{page.formula} {page.state}'.strip(), page.species, *cells.values()]) + '\n'
        rows += read_species_table(text) if cells else []
    columns = {'vib_modes': {'unit': 'cm-1'}, 'rot_constants': {'unit': 'cm-1'}, 'symmetry_number': {'unit': None}, 'linear': {'unit': None}}
    record = {'columns': columns, 'constants': {}, 'source': {'reference': f'{RELEASE}, experimental data'}}
    return record, rows


ROUNDING_LIMIT = 0.02  # at most 2 % apart: a value rounded to two or more digits (2.6 from 2.618); 4 from 4.07 is not "rounded"


def rounded_from(stored: float, value: float) -> bool:
    """True if the stored value is the table's value rounded to the stored value's digits (2.6 from 2.618), with at least two
    significant digits and at most 2 % apart (300 against 288 or 0.2 against 0.24 are differences, not rounding)"""
    digits = len(decimal.Decimal(repr(stored)).normalize().as_tuple().digits)  # significant digits as stored: 2.6 -> 2, 3393.3 -> 5
    if digits < 2 or abs(stored - value) > ROUNDING_LIMIT * abs(value):
        return False
    return math.isclose(float(f'{value:.{digits}g}'), stored, rel_tol=1.0e-12, abs_tol=0.0)


def compare_number(stored: float, value: float, attribute: str = '') -> str:
    if abs(stored - value) <= RELATIVE_TOLERANCE * abs(value):
        return 'match'
    return 'rounded' if attribute != 'Tref' and rounded_from(stored, value) else 'differs'


def compare(stored: Value, value: Value, attribute: str = '') -> str:
    """match (within 0.1 %), rounded (the table's value rounded to the stored digits; not for Tref, a condition) or differs; lists
    (vibrational modes) are compared sorted, value by value"""
    if not isinstance(stored, list) and not isinstance(value, list):
        return compare_number(stored, value, attribute)
    first, second = sorted(stored if isinstance(stored, list) else [stored]), sorted(value if isinstance(value, list) else [value])
    if len(first) != len(second):
        return 'differs'
    statuses = {compare_number(a, b, attribute) for a, b in zip(first, second, strict=True)}
    return 'differs' if 'differs' in statuses else 'rounded' if 'rounded' in statuses else 'match'


@dataclass
class SpeciesCheck:
    species: str
    attribute: str
    value: Value  # in the database
    status: str  # match, rounded, differs
    table: str
    row: str
    expected: Value


def recipe_selections(species: dict, tables: list[StoredTable]) -> tuple[list[tuple[str, list[str], list[str]]], list[str]]:
    """species_parameters for a rebuild: per table the species and attributes whose values it gives (✓ or ≈; not a diameter at
    another Tref), as (source, attributes, species); a value several tables give is taken from the first one (literature tables,
    then CCCBDB, NIST-JANAF), the others are named in the notes"""
    checks = explain_species(species, tables)
    assigned: dict[tuple[str, str], str] = {}
    chosen: dict[str, dict[str, set[str]]] = {}
    notes = []
    for table in tables:
        key = table.name.removeprefix('literature/')
        rows = {row.species: row for row in table.rows}
        for check in checks:
            if check.table != key or check.status not in ('match', 'rounded') or check.species not in rows:
                continue
            source = table.source_of(rows[check.species])
            first = assigned.get((check.species, check.attribute))
            if first is not None:
                if first != source and check.attribute != 'Tref':  # Tref: the same reference temperature in many tables, not a choice
                    notes.append(f'{check.species} {check.attribute}: from {first}, also in {source}')
                continue
            assigned[(check.species, check.attribute)] = source
            chosen.setdefault(source, {}).setdefault(check.species, set()).add(check.attribute)
    selections = []
    for source, by_species in chosen.items():
        groups: dict[tuple[str, ...], list[str]] = {}
        for name, attributes in by_species.items():  # species with the same attributes in one selection
            groups.setdefault(tuple(sorted(attributes, key=lambda item: ORDER.index(item) if item in ORDER else len(ORDER))), []).append(name)
        selections += [(source, list(attributes), sorted(names)) for attributes, names in groups.items()]
    return selections, notes


def explain_species(species: dict, tables: list[StoredTable]) -> list[SpeciesCheck]:
    """Every species attribute of a database that a stored table gives, compared with each table (match within 0.1 %)"""
    checks = []
    for table in tables:
        for row in table.rows:
            if row.species not in species:
                continue
            attributes = species[row.species].attributes
            for name, expected in si_values(table.record, row).items():
                if name not in attributes:
                    continue
                value = as_value(attributes[name])
                if value is None:
                    continue
                status = compare(value, expected, name)
                checks.append(SpeciesCheck(row.species, name, value, status, table.name.removeprefix('literature/'), row.row, expected))
    return checks


SCALES = {'dref': (1.0e-10, '10⁻¹⁰ m')}  # attribute -> (factor, unit) of the terminal columns: 4.17 instead of 4.17e-10


TEMPERATURE_DEPENDENT = ('dref',)  # a VHS diameter holds at its Tref: compared with a table at another Tref, it differs anyway


def other_tref(check: SpeciesCheck, checks: list[SpeciesCheck]) -> bool:
    """A differing diameter whose table has another Tref than the database (not comparable, shown as ~ instead of ✗)"""
    if check.status != 'differs' or check.attribute not in TEMPERATURE_DEPENDENT:
        return False
    return any(other.attribute == 'Tref' and other.status == 'differs' and other.species == check.species and other.table == check.table for other in checks)


UNITS = {'dref': 'm', 'Tref': 'K', 'CharaTempVib': 'K', 'CharaTempRot': 'K', 'MomentOfInertia': 'kg m²', 'Ediss_eV': 'eV', 'HeatOfFormation_K': 'K'}  # PICLas attribute -> unit (others dimensionless)


def unit_of(name: str) -> str:
    return SCALES.get(name, (1.0, UNITS.get(name, '')))[1]


def species_matrix(checks: list[SpeciesCheck], species: list[str], groups: list[tuple[str, list[str]]], labels: dict[str, str], width: Optional[int]) -> list[str]:
    """One bordered table: a row per species, per attribute the h5 value and a column per table (✓ or ✗ with the table's value)"""
    from piclas_db.common.table import Row, render, use_color  # noqa: PLC0415

    headers, joined, right = ['Species\n'], [], []
    for name, keys in groups:
        right.append(len(headers))
        unit = unit_of(name)
        headers.append(f'{name}\nh5' + (f' [{unit}]' if unit else ''))
        for key in keys:
            joined.append(len(headers) - 1)
            right.append(len(headers))
            headers.append(labels[key])

    def number(name: str, value: Value) -> str:
        return formatted(value, SCALES.get(name, (1.0, ''))[0])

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
                elif check.status == 'rounded':
                    cells.append(f'≈ {number(name, check.expected)}')
                    colors.append('yellow')
                else:
                    unclear = other_tref(check, checks)
                    cells.append(f'{"~" if unclear else "✗"} {number(name, check.expected)}')
                    colors.append('dim' if unclear else 'red')
        rows.append(Row(cells, colors))
    return render(headers, rows, width=width, shrinkable=[], align_right=tuple(right), color=use_color(), joined=tuple(joined)) if rows else []


def terminal(checks: list[SpeciesCheck], species: list[str], tables: list[StoredTable], width: Optional[int] = None) -> list[str]:
    """/Species for the terminal: one row per species; per attribute the h5 value and one column per table that gives it:
    ✓ (the same within 0.1 %) or ✗ with the value of the table; attributes that do not fit beside each other go into a second
    table below; a legend names the tables"""
    from piclas_db.common.style import styled  # noqa: PLC0415
    from piclas_db.common.table import paint, use_color  # noqa: PLC0415

    labels = {table.name.removeprefix('literature/'): table.name.removeprefix('literature/').replace('/', '\n', 1) for table in tables}  # bird-1994 / tablea2-vhs
    attributes = [name for name in ORDER if any(check.attribute == name for check in checks)]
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
    paint_ = lambda text, color: paint(text, color, use_color())  # noqa: E731
    lines.extend(
        [
            (
                f'{styled("Legend", "heading")}  {paint_("N2", "cyan")} species   {paint_("4.07", "value")} value in the h5 file   {paint_("✓", "green")} the same in the table (within 0.1 %)'
                f'   {paint_("✗ 4.17", "red")} differs: the value of the table'
            ),
            f'        {paint_("≈ 2.618", "yellow")} the file has the table\'s value rounded (2.6)   {paint_("~ 4.17", "dim")} a table at another Tref: not comparable',
        ]
    )
    return lines


INTRO = (
    'What is compared: each row is a species of the h5 file; per attribute (dref, Tref, omega, ...) the first column is the value in the',
    'file, each further column one species table in the store (paper / table). A ✓ says the table gives the same value, so the file\'s',
    'value can come from it (≈: rounded); ✗ shows the value the table gives instead. A row with no ✓ or ≈ in an attribute: no stored',
    'table explains it.',
)


def summary(checks: list[SpeciesCheck], species: list[str]) -> str:
    covered = {check.species for check in checks}
    differs = sum(check.status == 'differs' for check in checks)
    rounded = sum(check.status == 'rounded' for check in checks)
    unclear = sum(other_tref(check, checks) for check in checks)
    text = f'{len(species)} species, {len(covered)} with values in species tables: {len(checks) - differs - rounded} match'
    return text + (f', {rounded} rounded' if rounded else '') + f', {differs - unclear} differ' + (f', {unclear} at another Tref' if unclear else '')

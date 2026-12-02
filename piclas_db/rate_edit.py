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
"""Corrections of a rate table and its record by command (literature row, literature note), so that misprints and decisions are
fixed without editing CSV and YAML by hand: every change is checked (the table must still be readable) and its reason goes into the
record's notes. Comment lines of the table stay; the '# not converted: ROW' comment of a row that is added goes away."""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import csv
import io
import pathlib
from typing import Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import yaml

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.literature import LiteratureError, load_record
from piclas_db.rates import RateError, convert_reaction, read_rate_table
# ==================================================================================================================================

FIELDS = ('row', 'reaction', 'third_body', 'C', 'n', 'Td', 'Tx')


def add_note(record_path: pathlib.Path, note: str) -> None:
    """Append a note to the record's notes list (the record's other content and order unchanged)"""
    record = load_record(record_path)
    notes = record.get('notes') or []
    if note not in notes:
        notes.append(note)
    record['notes'] = notes
    record_path.write_text(yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=1000), encoding='utf-8')


def table_of(record_path: pathlib.Path) -> pathlib.Path:
    record = load_record(record_path)
    if not record.get('rate_table'):
        raise LiteratureError(f'{record_path}: not a rate table')
    return record_path.parent / str(record.get('data'))


def split(text: str) -> tuple[list[str], list[str], list[dict[str, str]]]:
    """Comment lines, header and rows of a rate table"""
    lines = text.splitlines()
    comments = [line for line in lines if line.startswith('#')]
    reader = csv.DictReader(io.StringIO('\n'.join(line for line in lines if not line.startswith('#'))))
    return comments, list(reader.fieldnames or FIELDS), [dict(row) for row in reader]


def joined(comments: list[str], header: list[str], rows: list[dict[str, str]]) -> str:
    output = io.StringIO()
    output.writelines(f'{line}\n' for line in comments if not line.startswith('# not converted:'))
    writer = csv.DictWriter(output, fieldnames=header, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    output.writelines(f'{line}\n' for line in comments if line.startswith('# not converted:'))
    return output.getvalue()


def bodies(row: dict[str, str]) -> list[str]:
    return [body.strip() for body in (row.get('third_body') or '').split(',') if body.strip()]


def select(rows: list[dict[str, str]], selector: str, path: pathlib.Path) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """The rows a selector means: 'ROW' every row with that label (a third-body block shares it), 'ROW@SPECIES' only the row of that
    third body; a row listing several species ("N2, O2, NO") is split, so that one species can be changed or deleted alone.
    Returns the (possibly split) rows and the selected ones."""
    label, _, species = selector.partition('@')
    if not species:
        matching = [row for row in rows if row['row'] == label]
        if not matching:
            raise LiteratureError(f'no row {label!r} in {path}')
        return rows, matching
    result: list[dict[str, str]] = []
    matching = []
    for row in rows:
        if row['row'] == label and species in bodies(row):
            others = [body for body in bodies(row) if body != species]
            if others:  # split: the other species keep their row
                result.append({**row, 'third_body': ', '.join(others)})
            single = {**row, 'third_body': species}
            result.append(single)
            matching.append(single)
        else:
            result.append(row)
    if not matching:
        raise LiteratureError(f'no row {label!r} with third body {species!r} in {path}')
    return result, matching


def edit_rows(record_path: pathlib.Path, operation: str, items: list[str], note: Optional[str] = None) -> list[str]:
    """add 'ROW,reaction,third body,C,n,Td,Tx' | set ROW[@SPECIES] FIELD=VALUE ... | delete ROW[@SPECIES] ... | keep ROW ...; returns lines describing the
    change. The table is written only if it is still readable as a rate table; the note goes into the record."""
    path = table_of(record_path)
    comments, header, rows = split(path.read_text(encoding='utf-8'))
    report: list[str] = []
    if operation == 'add':
        for item in items:
            cells = next(csv.reader([item]))
            if len(cells) != len(header):
                raise LiteratureError(f'add: {len(cells)} fields, the table has {len(header)} ({",".join(header)}): {item!r}')
            row = dict(zip(header, cells, strict=True))
            rows.append(row)
            comments = [line for line in comments if not line.startswith(f'# not converted: {row["row"]}:')]
            report.append(f'added    {item}')
    elif operation == 'set':
        if len(items) < 2:
            raise LiteratureError('set: ROW[@SPECIES] FIELD=VALUE [FIELD=VALUE ...]')
        changes = dict(item.split('=', 1) for item in items[1:])
        unknown = sorted(set(changes) - set(header))
        if unknown:
            raise LiteratureError(f'set: unknown field(s) {", ".join(unknown)} (fields: {", ".join(header)})')
        rows, matching = select(rows, items[0], path)
        for row in matching:
            before = ','.join(row[field] for field in header)
            row.update(changes)
            report.append(f'changed  {before}\n      -> {",".join(row[field] for field in header)}')
    elif operation == 'delete':
        for selector in items:
            rows, matching = select(rows, selector, path)
            report += [f'deleted  {",".join(row[field] for field in header)}' for row in matching]
            rows = [row for row in rows if row not in matching]
    elif operation == 'keep':
        labels = set(items)
        missing = labels - {row['row'] for row in rows}
        if missing:
            raise LiteratureError(f'keep: no row(s) {", ".join(sorted(missing))} in {path}')
        report += [f'deleted  {",".join(row[field] for field in header)}' for row in rows if row['row'] not in labels]
        rows = [row for row in rows if row['row'] in labels]
    else:
        raise LiteratureError(f'unknown operation {operation!r}: add, set, delete or keep')
    text = joined(comments, header, rows)
    try:
        read_rate_table(text)
    except RateError as e:
        raise LiteratureError(f'not changed, the table would not be readable: {e}') from e
    path.write_text(text, encoding='utf-8')
    if note:
        add_note(record_path, note)
        report.append(f'note     {note}')
    changed = [item.split(',', 1)[0] for item in items] if operation == 'add' else [items[0].partition('@')[0]] if operation == 'set' else []
    for row in rows:
        if row['row'] in changed:
            try:
                _, _, warning = convert_reaction(row['reaction'])
            except RateError as e:
                warning = str(e)
            if warning and 'not balanced' in warning:
                report.append(f'warning  row {row["row"]}: {warning}')
    return report


# fields of a record that are set by hand, by a short name
FIELD_PATHS = {
    'chemistry_model': ('quantity', 'assignment', 'chemistry_model'),
    'mixture': ('quantity', 'mixture'),
    'method': ('method',),
    'pair': ('quantity', 'assignment', 'pair'),
    'kind': ('quantity', 'assignment', 'kind'),
    'key': ('quantity', 'assignment', 'key'),
    'frame': ('columns', 'energy', 'frame'),
    'mass_amu': ('columns', 'energy', 'mass_amu'),  # projectile: needed for laboratory energies (frame=lab)
    'target_mass_amu': ('columns', 'energy', 'target_mass_amu'),
    'energy_unit': ('columns', 'energy', 'unit'),
}
NUMBERS = {'mass_amu', 'target_mass_amu'}


def set_fields(record_path: pathlib.Path, items: list[str]) -> list[str]:
    """Fields of a record by short names: chemistry_model, mixture, method, unit (of C for a rate table, of the cross section for a
    series), pair, kind, key, frame, mass_amu and target_mass_amu (laboratory energies), energy_unit; returns 'field: old -> new' lines. The record must stay readable."""
    record = load_record(record_path)
    report = []
    for item in items:
        name, sep, value = item.partition('=')
        if not sep:
            raise LiteratureError(f'set: {item!r} is not FIELD=VALUE')
        if name == 'unit':
            path: tuple[str, ...] = ('columns', 'rate', 'unit') if record.get('rate_table') else ('columns', 'cross_section', 'unit')
        elif name in FIELD_PATHS:
            path = FIELD_PATHS[name]
        else:
            raise LiteratureError(f'set: unknown field {name!r} (fields: unit, {", ".join(FIELD_PATHS)})')
        node = record
        for key in path[:-1]:
            if not isinstance(node.get(key), dict):
                node[key] = {}  # missing (or empty) in the record: created
            node = node[key]
        old = node.get(path[-1])
        if name in NUMBERS and value:
            try:
                node[path[-1]] = float(value)
            except ValueError as e:
                raise LiteratureError(f'set: {name} must be a number, not {value!r}') from e
        else:
            node[path[-1]] = value or None
        report.append(f'{".".join(path)}: {old} -> {value or None}')
    record_path.write_text(yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=1000), encoding='utf-8')
    load_record(record_path)  # still a record
    return report

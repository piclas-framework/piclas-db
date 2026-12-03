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
import argparse
import pathlib
import re
import shutil
from typing import Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import yaml

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db import config, wanted
from piclas_db.git import GitError
from piclas_db.rate_edit import add_note, edit_rows, set_fields
from piclas_db.common.table import paint, use_color
from piclas_db.literature import LiteratureError, load_record, add_extraction, check_extraction, extractions, find_extraction, papers, review, template
from piclas_db.sources.identify import slug
from piclas_db.store import Store, StoreEntry
# ==================================================================================================================================

CSV_TEMPLATE = """# Values exactly as printed in the paper, in the units given in the extraction record (columns: energy, cross_section[, uncertainty])
# Lines starting with # are comments. Delete these comment lines or keep them, as you like.
energy,cross_section
"""


FORMULA_TEMPLATE = """# Fit formula exactly as printed in the paper; E is the energy in the unit of the record (columns.energy.unit)
# Allowed: + - * / ** (or ^), exp, log, log10, sqrt, abs, numbers, E and the parameters below
expression: a / E**b
parameters: {a: 1.0, b: 0.5}
threshold: null   # energy below which the cross-section is zero (e.g. where the formula is not defined)
range: [1.0, 1000.0]   # validity range given in the paper
points: 200   # logarithmic grid over the range
"""


RATES_TEMPLATE = """# Reaction rate table exactly as printed: one row per reaction and third body; C in the unit of the record (columns.rate.unit)
# reaction: species as printed (N2+, NO+, e-), third bodies as M or A; third_body: species of the row, a list "N2, O2", others or all
# C: 3.0e22 or as printed 3.0^22; Tx: T, Ta (sqrt(T Tv)), Tv, Te
row,reaction,third_body,C,n,Td,Tx
"""


def kind_of(record: dict) -> str:
    """What an extraction holds, in words"""
    if record.get('raw_table'):
        return 'raw copy'
    if record.get('rate_table'):
        mixture = (record.get('quantity') or {}).get('mixture')
        model = ((record.get('quantity') or {}).get('assignment') or {}).get('chemistry_model')
        return 'rate table' + (f' ({mixture})' if mixture else '') + (f', {model}' if model else '')
    if record.get('parameter_table'):
        return 'parameter table'
    if record.get('formula'):
        return 'fit formula'
    return 'data series'


REVIEW = {'approved': ('✓ approved', 'green'), 'pending': ('! pending', 'yellow'), 'rejected': ('✗ rejected', 'red')}


def literature_table(store: Store, keys: list[str]) -> list[str]:
    """literature list: one bordered table, a line per paper (key, DOI, citation) followed by its extractions (page, table, kind,
    rows, method, review status in color); a summary line below. With keys: only those papers (a key or its start: park-199 lists all Park papers of the 1990s)."""
    from piclas_db.common.style import styled  # noqa: PLC0415
    from piclas_db.common.table import Row, render, use_color  # noqa: PLC0415

    known = papers(store)
    missing = [key for key in keys if not any(name.startswith(key) for name in known)]  # a key or its start: park-199
    if missing:
        raise LiteratureError(f'not in the store: {", ".join(missing)} (piclas-db literature list shows all papers)')
    stored = sorted(extractions(store), key=lambda e: str(e.meta.get('dataset')))
    rows: list[Row] = []
    counts = {'approved': 0, 'pending': 0, 'rejected': 0}
    shown = 0
    for name, paper in sorted(known.items()):
        if keys and not any(name.startswith(key) for key in keys):
            continue
        shown += 1
        kind = 'book scan' if paper.path.suffix.lower() in ('.djvu', '.djv') else 'paper'
        rows.append(Row([name, '', '', kind, '', '', '', str(paper.meta.get('doi') or ''), str(paper.meta.get('reference') or '')], colors=['bold', None, None, 'dim', None, None, None, 'dim', None]))
        for entry in stored:
            if not str(entry.meta.get('dataset', '')).startswith(name + '/'):
                continue
            record = entry.meta.get('extraction') or {}
            source = record.get('source') or {}
            status = str((record.get('review') or {}).get('status') or 'pending')
            counts[status] = counts.get(status, 0) + 1
            mark, color = REVIEW.get(status, (status, None))
            rows.append(
                Row(
                    [
                        '  ' + str(entry.meta.get('dataset', '')).partition('/')[2] + f'@{str(entry.meta.get("sha256"))[:8]}',
                        str(source.get('page') or '?'),
                        ', '.join(f'{label} {source[label]}' for label in ('table', 'figure', 'equation') if source.get(label)),
                        kind_of(record),
                        str((record.get('result') or {}).get('rows') or ''),
                        str(record.get('method') or ''),
                        mark,
                        '',
                        '',
                    ],
                    colors=[None, None, None, 'dim' if record.get('raw_table') else None, None, 'dim', color, None, None],
                )
            )
    header = ['Paper / extraction', 'Page', 'Table', 'Kind', 'Rows', 'Method', 'Review', 'DOI', 'Citation']
    # one line per entry: the citation gives way first (cut with …), then DOI and citation are left out on a narrow terminal, so that
    # the other columns, the key above all (grep, copy), keep their width; the whole citation: piclas-db store, or the record
    width = shutil.get_terminal_size((160, 24)).columns
    natural = [max([len(header[index]), *(len(row.cells[index]) for row in rows)]) for index in range(len(header))]
    shown_columns = len(header)
    if width < sum(natural[:8]) + 3 * 9 + 1 + 12:  # no room for the whole DOI and a citation of at least 12 characters
        shown_columns = 7 if width < sum(natural[:8]) + 3 * 8 + 1 else 8
        header = header[:shown_columns]
        for row in rows:
            row.cells = row.cells[:shown_columns]
            row.colors = row.colors[:shown_columns] if row.colors else row.colors
    if shown_columns == len(natural):
        room = max(width - sum(natural[:-1]) - 3 * len(header) - 1, 12)
        for row in rows:
            if len(row.cells[-1]) > room:
                row.cells[-1] = row.cells[-1][: room - 1] + '…'
    lines = render(header, rows, shrinkable=[index for index in (8, 7, 3) if index < shown_columns], align_right=(4,), color=use_color())
    if shown_columns < len(natural):
        lines.append(styled(f'(terminal too narrow for {"DOI and citation" if shown_columns == 7 else "the citation"}: a wider window, or piclas-db store)', 'quiet'))
    total = sum(counts.values())
    summary = f'{shown} paper(s), {total} extraction(s): ' + ', '.join(styled(f'{counts[status]} {REVIEW[status][0][2:]}', role) for status, role in (('approved', 'ok'), ('pending', 'check'), ('rejected', 'error')))
    wanted_count = len(wanted.load(store))
    lines.append(summary + (f'; {wanted_count} paper(s) wanted (piclas-db literature wanted)' if wanted_count else ''))
    if counts['pending']:
        commands = [  # command, what it does (aligned, the comment in gray like a shell comment)
            ('piclas-db literature checklist PAPER/NAME', 'the steps of one review, explained, with check boxes'),
            ('piclas-db literature checklist PAPER/NAME --markdown -o issue.md', 'the same as a GitLab issue body to assign to a reviewer'),
            ('piclas-db literature checklist --pending --markdown -o issues/', 'one issue file for every pending extraction'),
            ('piclas-db literature review PAPER/NAME --approve --reviewer "Name" --notes "..."', 'the end of a review: approve (or --reject) with notes'),
        ]
        width = max(len(command) for command, _ in commands)
        lines.append(styled('  review:', 'heading'))
        lines += ['    ' + styled(command.ljust(width), 'command') + styled(f'  # {comment}', 'quiet') for command, comment in commands]
    return lines


def extraction_line(entry: StoreEntry) -> str:
    """One line of literature list: name, page (PDF page, printed page in brackets as recorded), table or figure, kind, rows, method,
    review status"""
    record = entry.meta.get('extraction') or {}
    source = record.get('source') or {}
    name = str(entry.meta.get('dataset', '')).partition('/')[2] + f'@{str(entry.meta.get("sha256"))[:8]}'
    where = ', '.join(f'{label} {source[label]}' for label in ('table', 'figure') if source.get(label))
    rows = (record.get('result') or {}).get('rows')
    status = (record.get('review') or {}).get('status')
    return f'{name:32s} p. {source.get("page") or "?"!s:14s} {where:12s} {kind_of(record)}' + (f', {rows} rows' if rows is not None else '') + f', {record.get("method")}, review {status}'


def reading(path: pathlib.Path) -> tuple[str, dict]:
    """The rate table of a reading: a CSV, or a record (.extraction.yaml) with the CSV next to it; the record ({} for a CSV)"""
    if path.name.endswith(('.yaml', '.yml')):
        record = load_record(path)
        if not record.get('rate_table'):
            raise LiteratureError(f'{path}: not a rate table')
        return (path.parent / str(record.get('data'))).read_text(encoding='utf-8'), record
    try:
        return path.read_text(encoding='utf-8'), {}
    except (OSError, UnicodeDecodeError) as e:
        raise LiteratureError(f'cannot read {path}: {e}') from e


def recorded(note: str, printed: str, entered: str) -> bool:
    """A note records the decision if it names the other reading's reaction and, apart from it, the products of this one (spaces and
    arrows aside): 'rows 22-31: printed NO + M -> O + O + M (misprint), entered as N + O + M'"""

    def squeezed(text: str) -> str:
        return re.sub(r'\s+|→|->|⇌', '', text)

    text, other = squeezed(note), squeezed(printed)
    return other in text and squeezed(entered.rsplit('->', maxsplit=1)[-1]) in text.replace(other, '')


def compare_tables(first: pathlib.Path, second: pathlib.Path) -> int:
    """literature compare: two readings of one table (double entry), row by row per third body; for every difference the commands
    that resolve it, whichever reading the page shows to be wrong; exit code 1 if they differ"""
    from piclas_db import rates  # noqa: PLC0415
    from piclas_db.common.style import MARKS, ROLES, marked, styled  # noqa: PLC0415
    from piclas_db.common.table import HIGHLIGHT, paint_marked  # noqa: PLC0415

    (text_a, record_a), (text_b, record_b) = reading(first), reading(second)
    same, differences = rates.compare_details(text_a, text_b)
    record = str(first) if record_a else '<the record (.extraction.yaml) of the first reading>'
    print(styled('first:  ', 'quiet') + str(first))
    print(styled('second: ', 'quiet') + str(second))
    problems: list[tuple[str, str, list[tuple[str, str]]]] = []  # (role, what, [(when, command)])
    for label, path, field in (('unit of C', ('columns', 'rate', 'unit'), 'columns.rate.unit'), ('chemistry model', ('quantity', 'assignment', 'chemistry_model'), 'quantity.assignment.chemistry_model')):
        values = []
        for content in (record_a, record_b):
            value = content
            for key in path:
                value = (value or {}).get(key) if isinstance(value, dict) else None
            values.append(value)
        if record_a and record_b and values[0] != values[1]:
            short = {'columns.rate.unit': 'unit', 'quantity.assignment.chemistry_model': 'chemistry_model'}[field]
            problems.append(('error', f'records differ: {label} {values[0]} vs. {values[1]}', [('the first is wrong', f'piclas-db literature set {first} "{short}={values[1]}"')]))

    def column_body(row: object, body: str) -> str:
        """The third body as the table's column has it: empty where the reaction names the partner itself (Laux: NO + O2 -> N + O + O2)"""
        species = re.split(r'\s*\+\s*|\s*->\s*', str(getattr(row, 'reaction', '')))
        return '' if body in species and not {'M', 'A'} & set(species) else body  # with M or A the third body is in its column

    def selector(row: object, body: str) -> str:
        label, body = str(getattr(row, 'row', '?')), column_body(row, body)
        return f'{label}@{body}' if body else label  # one row of a third-body block

    notes = [str(note) for note in (record_a.get('notes') or [])] if record_a else []
    decided = [
        difference
        for difference in differences
        if difference.kind == 'reaction' and difference.first and difference.second and any(recorded(note, difference.second.reaction, difference.first.reaction) for note in notes)
    ]
    differences = [difference for difference in differences if difference not in decided]
    for difference in differences:
        if difference.kind == 'differs' and difference.first and difference.second:
            values = ' '.join(f'{name}={value}' for name, _, value in difference.fields)
            what = ', '.join(f'{name} {u} vs. {v}' for name, u, v in difference.fields)
            problems.append(
                (
                    'error',
                    difference.text(),
                    [
                        (
                            'your reading is wrong',
                            f'piclas-db literature row {record} set {selector(difference.first, difference.body)} {values} --note "row {difference.first.row}: corrected after the double entry ({what})"',
                        ),
                        ('the second is wrong', f'piclas-db literature note {record} "second reading wrong in row {difference.first.row} ({what}); the page shows the first"'),
                    ],
                )
            )
        elif difference.kind == 'reaction' and difference.first and difference.second:
            rows = sorted({row.row for row in (difference.first,)} | set())
            problems.append(
                (
                    'check',
                    difference.text(),
                    [
                        (
                            'a decision (a misprint corrected in one reading): record it once',
                            f'piclas-db literature note {record} "rows with {difference.first.reaction}: printed {difference.second.reaction}, entered as {difference.first.reaction} (misprint)"',
                        ),
                        ('your reading is wrong', f'piclas-db literature row {record} set ROW "reaction={difference.second.reaction}" --note "..."   (for each of the {len(difference.bodies)} row(s))'),
                    ],
                )
            )
            del rows
        elif difference.kind == 'first' and difference.first:
            problems.append(
                (
                    'check',
                    difference.text(),
                    [
                        ('not on the page', f'piclas-db literature row {record} delete {selector(difference.first, difference.body)} --note "row {difference.first.row}: not in the table (double entry)"'),
                        ('the second missed it', f'piclas-db literature note {record} "second reading misses row {difference.first.row}{" [" + difference.body + "]" if difference.body else ""}"'),
                    ],
                )
            )
        elif difference.kind == 'second' and difference.second:
            row = difference.second
            body = column_body(row, difference.body)
            line = f'{row.row},{row.reaction},{f"{body}" if "," not in body else chr(34) + body + chr(34)},{row.C:.6g},{row.n!r},{row.Td:g},{row.Tx}'
            problems.append(
                (
                    'check',
                    difference.text(),
                    [
                        ('your reading missed it', f'piclas-db literature row {record} add "{line}" --note "row {row.row}: added after the double entry"'),
                        ('not on the page', f'piclas-db literature note {record} "second reading has a row {row.row}{" [" + difference.body + "]" if difference.body else ""} that is not in the table"'),
                    ],
                )
            )
    for difference in decided:  # a misprint corrected in one reading, recorded in the first reading's notes
        print(marked(f'decided (in the notes): {difference.text().removeprefix("reaction differs:").strip()}', 'ok'))
    if not problems:
        agreed = same + sum(len(difference.bodies) for difference in decided)
        print(marked(f'{agreed} row(s) agree, the two readings agree' + (' (with the decisions above)' if decided else ''), 'ok'))
        if record_a:
            print(styled('  next:', 'heading'))
            print('    ' + styled(f'piclas-db literature note {first} "compared with the second reading {second} (literature compare): agree"', 'command'))
            print('    ' + styled(f'piclas-db literature add -n {first} --compare <database.h5>', 'command'))
        return 0
    print(marked(f'{same} row(s) agree, {len(problems)} difference(s)', 'error'))
    print(styled('  Look each one up on the page: one of the two readings is wrong there, or a decision (misprint) differs. Then:', 'heading'))
    for role, what, commands in problems:
        print('    ' + (paint_marked(f'{MARKS[role]} {what}', ROLES[role], HIGHLIGHT, use_color()) if role == 'error' else marked(what, role)))
        for when, command in commands:
            print(styled(f'        {when}: ', 'quiet') + styled(command, 'command'))
    print(styled('  then compare again:', 'heading'))
    print('    ' + styled(f'piclas-db literature compare {first} {second}', 'command'))
    return 1


def legend(color: bool) -> list[str]:
    """What the marks and colours of the database comparison mean (with colours: the colours themselves as examples)"""
    from piclas_db.common.table import paint  # noqa: PLC0415

    return [
        'Legend:',
        f'  {paint("= name", "green", color)}   the database has a reaction with the same C, n and T_d (its name)',
        f'  {paint("≠ name", "red", color)}   other values: the closest reaction of the database and what differs; in such a row',
        f'           {paint("yellow", "yellow", color)}  the row (label, reaction, third body), to find it',
        f'           {paint("green", "green", color)}   a value (C, n, T_d) that matches the database',
        f'           {paint("red", "red", color)}     a value that differs',
        f'  {paint("–", "dim", color)}        no such reaction in the database, or not in the record\'s chemistry model (e.g. recombinations and the',
        '           reverse of exchange reactions, which PICLas computes from the forward rate); "in:" names the models that have it',
        '  With a chemistry model in the record, only that model\'s reactions are compared. Without one (a paper no model cites',
        '  directly), all models are: `=` then names the models that take the paper\'s values, and `≠` (gray) is another paper\'s reaction.',
        '  Tx is not compared (the database has no controlling temperature). C twice: as in the paper (its unit in the header, to find',
        '  it on the page) and converted to PICLas units (m^3/s per molecule, m^6/s for three-body reactions), which is compared.',
    ]


def store_hint(record_path: pathlib.Path, record: dict) -> list[str]:
    """The commands to store what the dry run checked: the raw copy first if it lies next to the record (derived_from), the record,
    then push (colors: common/style.py)"""
    from piclas_db.common.style import styled  # noqa: PLC0415

    commands = []
    raw = str(record.get('derived_from') or '').rpartition('/')[2].partition('@')[0]
    if raw and (record_path.parent / f'{raw}.extraction.yaml').exists():
        commands.append(f'piclas-db literature add {record_path.parent / f"{raw}.extraction.yaml"}')
    commands += [f'piclas-db literature add {record_path}', 'piclas-db push']
    return [styled('  next: store it', 'heading')] + ['    ' + styled(command, 'command') for command in commands]


def checkout(store: Store, name: str, output: pathlib.Path) -> list[str]:
    """A stored extraction into a working folder: its data file and its record (data pointing to the copy), for a review or a new
    version; nothing in the store changes. Returns the lines to print (the files, the paper's path, the next command)"""
    import shutil  # noqa: PLC0415

    from piclas_db.common.style import styled  # noqa: PLC0415

    entry = find_extraction(store, name)
    record = dict(entry.meta.get('extraction') or {})
    base = str(entry.meta.get('dataset')).rpartition('/')[2]
    output.mkdir(parents=True, exist_ok=True)
    data = output / f'{base}{"".join(entry.path.suffixes[-1:]) if not entry.path.name.endswith(".formula.yaml") else ".formula.yaml"}'
    shutil.copyfile(entry.path, data)
    record['data'] = data.name
    record_path = output / f'{base}.extraction.yaml'
    record_path.write_text(yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=1000), encoding='utf-8')
    paper = papers(store).get(str(entry.meta.get('dataset')).partition('/')[0])
    lines = [f'{entry.meta.get("dataset")}@{str(entry.meta.get("sha256"))[:8]} -> {record_path}, {data}']
    if paper:
        lines.append('  paper: ' + styled(f'xdg-open {paper.path}', 'command') + styled(f'   ({where_of(record)})', 'quiet'))
    lines += [styled('  next:', 'heading'), '    ' + styled(f'piclas-db literature add -n {record_path}', 'command')]
    return lines


def where_of(record: dict) -> str:
    from piclas_db.review_steps import where  # noqa: PLC0415

    return where(record)


def checklist(store: Store, args: argparse.Namespace) -> int:
    """literature checklist: the review steps of one extraction (or of every pending one), on the terminal or as Markdown"""
    from piclas_db import review_steps  # noqa: PLC0415

    if args.pending:
        entries = [entry for entry in extractions(store) if str(((entry.meta.get('extraction') or {}).get('review') or {}).get('status') or 'pending') == 'pending']
    elif len(args.arguments) == 1:
        entries = [find_extraction(store, args.arguments[0])]
    else:
        raise LiteratureError('usage: piclas-db literature checklist PAPER/NAME[@SHA] [--markdown] [-o FILE] | --pending [--markdown] [-o DIR]')
    known = papers(store)
    output = pathlib.Path(args.output) if args.output != '.' else None
    for entry in sorted(entries, key=lambda item: str(item.meta.get('dataset'))):
        paper = known.get(str(entry.meta.get('dataset')).partition('/')[0])
        text = review_steps.markdown(entry, paper) if args.markdown else review_steps.terminal(entry, paper)
        if output is None:
            print(text + ('\n' if args.pending else ''))
            continue
        target = output / f'{str(entry.meta.get("dataset")).replace("/", "--")}.md' if args.pending else output
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding='utf-8')
        print(f'{entry.meta.get("dataset")}: {target}')
    if args.pending and not entries:
        print('no pending extractions')
    return 0


def check_species_table(record: dict, data_path: pathlib.Path, database: Optional[str], record_path: pathlib.Path) -> int:
    """literature add -n of a species parameter table: every row as understood (SI values), with a database each value compared"""
    from piclas_db.common.style import command_line, marked, styled  # noqa: PLC0415
    from piclas_db.readers import read_database  # noqa: PLC0415
    from piclas_db.species_tables import as_value, compare, formatted, read_species_table, si_values  # noqa: PLC0415

    from piclas_db.common.table import Row, render, use_color  # noqa: PLC0415

    species = read_database(database).species if database else {}
    rows = read_species_table(data_path.read_text(encoding='utf-8'))
    print(styled(f'{data_path.name}: {len(rows)} species, as piclas-db understands them (SI units)' + (f', compared with {pathlib.Path(database).name}' if database else ''), 'heading'))
    attributes = list(dict.fromkeys(name for row in rows for name in si_values(record, row)))  # Tref, omega, dref, alpha in table order
    header = ['Row', 'Species']
    for name in attributes:
        header += [f'{name} table', 'h5'] if database else [name]
    table_rows = []
    counts = {'match': 0, 'rounded': 0, 'differ': 0, 'missing': 0}
    for row in rows:
        values = si_values(record, row)
        entry = species.get(row.species)
        cells, colors = [row.row, row.species], [None, 'bold']
        for name in attributes:
            value = values.get(name)
            stored_value = entry.attributes.get(name) if entry is not None else None
            stored = as_value(stored_value) if stored_value is not None else None  # a number or a list (vibrational modes)
            if value is None:
                cells += ['', ''] if database else ['']
                colors += [None, None] if database else [None]
                continue
            if not database:
                cells.append(formatted(value))
                colors.append(None)
            elif stored is None:
                cells += [formatted(value), '–']
                colors += [None, 'dim']
                counts['missing'] += 1
            elif compare(stored, value, name) == 'match':
                cells += [f'✓ {formatted(value)}', formatted(stored)]
                colors += ['green', 'dim']
                counts['match'] += 1
            elif compare(stored, value, name) == 'rounded':
                cells += [f'≈ {formatted(value)}', formatted(stored)]
                colors += ['yellow', 'yellow']
                counts['rounded'] += 1
            else:
                cells += [f'✗ {formatted(value)}', formatted(stored)]
                colors += ['red', 'red']
                counts['differ'] += 1
        table_rows.append(Row(cells, colors=colors))
    pairs = tuple(range(2, len(header), 2)) if database else ()  # no line between the table's and the file's value of an attribute
    print('\n'.join(render(header, table_rows, align_right=tuple(range(2, len(header))), color=use_color(), joined=pairs)))
    if database:
        print(
            styled(
                f'{counts["match"]} value(s) match, {counts["rounded"]} rounded (≈: the file has the table\'s value rounded to its digits), {counts["differ"]} differ, {counts["missing"]} not in the file (– : the file has no such species or attribute)',
                'quiet',
            )
        )
    print(marked('readable; store it with:', 'ok'))
    print(command_line(f'piclas-db literature add {record_path}', 'stores the table (review pending)'))
    return 0


def compare_species_tables(first: pathlib.Path, second: pathlib.Path) -> int:
    """Two readings of one species parameter table (double entry): every species and value of the first against the second"""
    from piclas_db.common.style import command_line, marked, styled  # noqa: PLC0415
    from piclas_db.species_tables import formatted, read_species_table  # noqa: PLC0415

    tables = []
    for path in (first, second):
        record = load_record(path)
        tables.append({row.species: row for row in read_species_table((path.parent / str(record.get('data'))).read_text(encoding='utf-8'))})
    differences = []
    for name in sorted(set(tables[0]) | set(tables[1])):
        a, b = tables[0].get(name), tables[1].get(name)
        if a is None or b is None:
            differences.append(f'{name}: only in the {"second" if a is None else "first"} reading')
            continue
        differences.extend(
            f'{name} {attribute}: {formatted(a.values[attribute]) if attribute in a.values else "–"} vs. {formatted(b.values[attribute]) if attribute in b.values else "–"}'
            for attribute in sorted(set(a.values) | set(b.values))
            if a.values.get(attribute) != b.values.get(attribute)
        )
    if not differences:
        print(marked(f'the two readings agree ({len(tables[0])} species)', 'ok'))
        return 0
    print(marked(f'{len(differences)} difference(s): look each one up on the page and correct the reading that is wrong (its CSV)', 'error'))
    for line in differences:
        print(styled(f'    ✗ {line}', 'error'))
    print(command_line(f'piclas-db literature compare {first} {second}', 'compare again after the correction'))
    return 1


def check_only(store: Store, record_path: pathlib.Path, compare: Optional[str]) -> int:
    """literature add -n: validate the record, show what would be stored; rate tables row by row, optionally compared with a database"""
    from piclas_db import rates  # noqa: PLC0415
    from piclas_db.common.table import HIGHLIGHT, Row, paint, render, use_color  # noqa: PLC0415

    record, data_path, table = check_extraction(store, record_path)
    paper, name = record['source']['paper'], record['name']
    if record.get('species_table'):
        return check_species_table(record, data_path, compare, record_path)
    if not record.get('rate_table'):
        rows = len(table.energy) if not (record.get('parameter_table') or record.get('raw_table')) else record.get('result', {}).get('rows')  # tables: counted by the check
        print(f'valid: literature/{paper}/{name} ({rows} rows) would be stored (dry run, nothing stored)')
        if not (record.get('parameter_table') or record.get('raw_table')) and len(table.energy):  # a series or formula: its picture
            from piclas_db.check_plot import series_pdf  # noqa: PLC0415
            from piclas_db.common.style import styled  # noqa: PLC0415
            from piclas_db.literature import to_si  # noqa: PLC0415

            database = None
            if compare:
                from piclas_db.readers import read_database  # noqa: PLC0415

                database = read_database(compare)
            path, shown = series_pdf(record_path, record, to_si(record, table), database, (table.energy, table.cross_section))
            print(styled(f'  picture: {path}', 'quiet') + (styled(f' (with {shown} of {compare}, dashed)', 'quiet') if shown else ''))
            if compare and not shown:
                print(styled(f'  {compare} has no dataset with this assignment to draw beside it', 'quiet'))
        print('\n'.join(store_hint(record_path, record)))
        return 0
    unit = str(((record.get('columns') or {}).get('rate') or {}).get('unit'))
    model = ((record.get('quantity') or {}).get('assignment') or {}).get('chemistry_model')
    rate_rows = rates.read_rate_table(data_path.read_text(encoding='utf-8'))
    database = None
    if compare:
        from piclas_db.readers import read_database  # noqa: PLC0415

        database = read_database(compare)
    compared_model = model
    if database is not None and model and not any(rates.in_model(reaction.attributes, model) for reaction in database.reactions.values()):
        # the record names a model the database does not have (Park 1990): its values may still be in other models, so all are compared
        print(paint(f'no chemistry model {model} in {compare}: all its models compared (= names the models with these values)', 'yellow', use_color()))
        compared_model = None
    header, lines, counts = rates.preview(rate_rows, unit, database, compared_model)
    print(
        f'valid: literature/{paper}/{name} (p. {(record.get("source") or {}).get("page")}, table {(record.get("source") or {}).get("table")}): {len(rate_rows)} rows, {len({str(row.key) for row in rate_rows})} reactions, C in {unit} -> m^3/s per molecule, chemistry model {model or "(none)"} (dry run, nothing stored)'
    )
    color = use_color()
    MARKS = {'=': 'green', '≠': 'red', '–': 'dim'}  # same values, other values (the closest reaction), no such reaction
    compared = {'C': header.index('C (PICLas)'), 'n': header.index('n'), 'T_d': header.index('T_d')}
    rows = []
    for line in lines:
        mark = MARKS.get(line[-1][:1]) if database is not None else None
        colors: list[Optional[str]] = [None] * (len(line) - 1) + [mark]
        if mark == 'red' and not compared_model:  # no model of its own: the closest reaction is another paper's, other values are expected
            colors = [None] * (len(line) - 1) + ['dim']
        elif mark == 'red':  # other values: the row's name yellow (to find it), each compared value green if it matches, red if not
            wrong = rates.differing_fields(line[-1].split(': ', 1)[1].split('; ')) if ': ' in line[-1] else set(compared)
            for index in range(compared['C'] - 1):  # the row's name, up to the paper's C
                colors[index] = 'yellow'
            for name, index in compared.items():
                colors[index] = 'red' if name in wrong else 'green'
            colors[compared['C'] - 1] = colors[compared['C']]  # the paper's C like the converted one
        rows.append(Row(line, colors=colors, marks={len(line) - 1: HIGHLIGHT} if mark == 'red' and compared_model else {}))
    print('\n'.join(render(header, rows, shrinkable=[1, len(header) - 1] if database else [1], color=color)))
    if database is not None:
        others = f'{counts["differs"]} with other papers\' values (≠, gray: no chemistry model in the record)' if not compared_model else f'{counts["differs"]} with other values (≠)'
        summary = [paint(f'{counts["same"]} row(s) with the same values (=)', 'green', color), paint(others, 'dim' if not compared_model else 'red', color)]
        print(f'{compare}: ' + ', '.join(summary) + f', {counts["absent"]} reaction(s) not in the database{" model " + str(compared_model) if compared_model else ""} (–)')
        print('\n'.join(legend(color)))
    from piclas_db.check_plot import rates_pdf  # noqa: PLC0415
    from piclas_db.common.style import styled  # noqa: PLC0415

    path = rates_pdf(record_path, record, rate_rows, unit, database, compared_model)
    print(styled(f'  picture: {path} (k(T_x) per reaction, one page each' + (', the database dashed' if database is not None else '') + ')', 'quiet'))
    print('\n'.join(store_hint(record_path, record)))
    return 0


def fill_from_pages(paper: StoreEntry, attributes: list[str], record: dict) -> str:
    """CSV rows read from the text of web pages saved as PDF (CCCBDB, NIST-JANAF; template --fill), printed as a table with the
    notes on what was chosen; the record notes that piclas-db read them"""
    import csv  # noqa: PLC0415
    import io  # noqa: PLC0415

    from piclas_db.common.style import marked, styled  # noqa: PLC0415
    from piclas_db.common.table import Row, render, use_color  # noqa: PLC0415
    from piclas_db.extract.web_pages import fill_rows  # noqa: PLC0415

    rows, notes = fill_rows(paper.path, attributes)
    if not rows:
        raise LiteratureError(f'--fill: no CCCBDB or NIST-JANAF page with {", ".join(attributes)} found in {paper.path.name} (other pages: type the values by hand)')
    print(styled(f'read from {paper.path.name} (the text of the saved pages): {len(rows)} row(s)', 'heading'))
    print('\n'.join(render(['Row', 'Species', *attributes], [Row(row, [None, 'bold']) for row in rows], color=use_color())))
    for note in notes:
        print('  ' + marked(note, 'check'))
    print(marked('a reading by piclas-db: compare it with your own reading of the pages (literature compare), as a second reading', 'check'))
    record.setdefault('notes', [])
    record['notes'] = [*([record['notes']] if isinstance(record['notes'], str) else record['notes']), 'values read by piclas-db from the text of the saved pages (template --fill)', *notes]
    out = io.StringIO()
    csv.writer(out, lineterminator='\n').writerows(rows)
    return out.getvalue()


def run(args: argparse.Namespace) -> int:
    """Data from papers: create entry templates, store extractions with their record, review them, list them"""
    store = Store(args.store)
    try:
        if args.action == 'template':
            if len(args.arguments) != 2:
                raise LiteratureError('usage: piclas-db literature template PAPER NAME [--page P --table T | --figure F]')
            paper_name, name = slug(args.arguments[0]), slug(args.arguments[1])
            known = papers(store)
            if paper_name not in known:
                raise LiteratureError(f'paper {paper_name} not in the store (piclas-db import <pdf> --literature {paper_name} --doi ...)')
            directory = pathlib.Path(args.output)
            directory.mkdir(parents=True, exist_ok=True)
            record_file, data_file = directory / f'{name}.extraction.yaml', directory / f'{name}.csv'
            if record_file.exists() or data_file.exists():
                raise LiteratureError(f'{record_file} or {data_file} exists already')
            record = template(known[paper_name], name, args.page, args.table, args.figure, args.method, args.equation, args.formula, rates=args.rates)
            if args.formula:
                data_file = directory / f'{name}.formula.yaml'
                if data_file.exists():
                    raise LiteratureError(f'{data_file} exists already')
                text = FORMULA_TEMPLATE
                if args.parameters_from:
                    column = int(args.column) if str(args.column or '').isdigit() else args.column
                    text = text.replace(
                        'parameters: {a: 1.0, b: 0.5}\n',
                        'parameters: {}   # further constants\n'
                        + yaml.safe_dump({'parameters_from': {'table': args.parameters_from, 'column': column or 1, 'rows': {}}}, sort_keys=False, allow_unicode=True)
                        + '# rows: parameter name -> row label of the table, only where they differ (labels compared without spaces)\n',
                    )
                data_file.write_text(text)
            elif args.rates:
                data_file.write_text(RATES_TEMPLATE)
            elif args.species_parameters:
                from piclas_db.species_tables import ATTRIBUTES, species_record  # noqa: PLC0415

                attributes = [name.strip() for name in args.species_parameters.split(',') if name.strip()]
                unknown = [name for name in attributes if name not in ATTRIBUTES]
                if unknown or not attributes:
                    raise LiteratureError(f'--species-parameters: columns ({", ".join(ATTRIBUTES)}), got {", ".join(unknown) or "none"}')
                constants = {}
                for item in args.constant:
                    key, _, value = item.partition('=')
                    if key not in ATTRIBUTES or not value:
                        raise LiteratureError(f'--constant {item!r}: ATTRIBUTE=VALUE with an attribute of {", ".join(ATTRIBUTES)}')
                    constants[key] = float(value)
                for key in ('columns', 'quantity'):
                    record.pop(key, None)
                record.update(species_record(attributes, constants))
                text = f'# one row per species of the table, PICLas names (N2, O2, Ar, CO2); empty cell: not given\nrow,species,{",".join(attributes)}\n'
                if args.fill:
                    text += fill_from_pages(known[paper_name], attributes, record)
                data_file.write_text(text)
            else:
                data_file.write_text(CSV_TEMPLATE)
            record_file.write_text(yaml.safe_dump(record, sort_keys=False, allow_unicode=True, width=1000))
            if getattr(args, 'fill', False) and args.species_parameters:
                print(f'Check the values in {data_file} against the pages (compare with your own reading: literature compare), then:')
            else:
                print(f'Enter the values in {data_file}, complete {record_file} (units, created.by, quantity, accuracy), then:')
            print(f'  piclas-db literature add {record_file}')
        elif args.action == 'set':
            if len(args.arguments) < 2:
                raise LiteratureError('usage: piclas-db literature set RECORD.yaml FIELD=VALUE ... (chemistry_model, unit, mixture, method, pair, kind, key, frame, mass_amu, target_mass_amu, energy_unit)')
            from piclas_db.common.style import marked  # noqa: PLC0415

            for line in set_fields(pathlib.Path(args.arguments[0]), args.arguments[1:]):
                print('  ' + marked(line, 'ok'))
        elif args.action == 'note':
            if len(args.arguments) != 2:
                raise LiteratureError('usage: piclas-db literature note RECORD.yaml "TEXT"')
            add_note(pathlib.Path(args.arguments[0]), args.arguments[1])
            print(paint(f'note added to {args.arguments[0]}: ', 'green', use_color()) + args.arguments[1])
        elif args.action == 'row':
            if len(args.arguments) < 3:
                raise LiteratureError('usage: piclas-db literature row RECORD.yaml add "ROW,reaction,third body,C,n,Td,Tx" | set ROW FIELD=VALUE ... | delete ROW ... | keep ROW ... [--note "why"]')
            from piclas_db.common.style import marked, styled  # noqa: PLC0415

            for line in edit_rows(pathlib.Path(args.arguments[0]), args.arguments[1], args.arguments[2:], args.note):
                print('  ' + (marked(line.removeprefix('warning  '), 'check') if line.startswith('warning') else line))
            print('  ' + marked('checked and written', 'ok') + '; next: ' + styled(f'piclas-db literature add -n {args.arguments[0]}', 'command'))
        elif args.action == 'compare':
            if len(args.arguments) != 2:
                raise LiteratureError('usage: piclas-db literature compare FIRST SECOND (two readings of one table: rate tables or their records)')
            first, second = pathlib.Path(args.arguments[0]), pathlib.Path(args.arguments[1])
            if first.name.endswith('.extraction.yaml') and load_record(first).get('species_table'):
                return compare_species_tables(first, second)
            return compare_tables(first, second)
        elif args.action == 'add' and args.dry_run:
            if len(args.arguments) != 1:
                raise LiteratureError('usage: piclas-db literature add -n RECORD.yaml [--compare DATABASE.h5]')
            return check_only(store, pathlib.Path(args.arguments[0]), args.compare)
        elif args.action == 'add':
            if len(args.arguments) != 1:
                raise LiteratureError('usage: piclas-db literature add RECORD.yaml')
            entry = add_extraction(store, pathlib.Path(args.arguments[0]), by=config.require_identity())
            print(f'stored  literature/{entry.meta["dataset"]}@{str(entry.meta["sha256"])[:8]} ({entry.meta["extraction"]["result"]["rows"]} rows, review pending)')
            print(f'Review it against the paper: piclas-db literature review {entry.meta["dataset"]} --approve')
        elif args.action == 'review':
            if len(args.arguments) != 1 or args.approve == args.reject:
                raise LiteratureError('usage: piclas-db literature review PAPER/NAME[@SHA] (--approve | --reject) [--reviewer NAME] [--notes TEXT]')
            args.reviewer = args.reviewer or config.require_identity()  # default: the configured user
            entry = find_extraction(store, args.arguments[0])
            status = 'approved' if args.approve else 'rejected'
            review(store, entry, status, args.reviewer, args.notes)
            print(f'{entry.meta["dataset"]}: {status} by {args.reviewer}')
        elif args.action == 'checkout':
            if len(args.arguments) != 1:
                raise LiteratureError('usage: piclas-db literature checkout PAPER/NAME[@SHA] [-o DIR]')
            print('\n'.join(checkout(store, args.arguments[0], pathlib.Path(args.output))))
        elif args.action == 'checklist':
            return checklist(store, args)
        elif args.action == 'want':
            if len(args.arguments) != 1 or not args.reference:
                raise LiteratureError('usage: piclas-db literature want KEY --reference TEXT [--doi DOI] [--needed-for TEXT] [--note TEXT]')
            if args.arguments[0] in papers(store):
                raise LiteratureError(f'{args.arguments[0]} is already in the store')
            name = wanted.add(store, args.arguments[0], args.reference, args.needed_for, args.doi, args.note, by=config.require_identity())
            print(f'{name}: on the wanted list ({len(wanted.load(store))} paper(s) wanted)')
        elif args.action == 'unwant':
            if len(args.arguments) != 1:
                raise LiteratureError('usage: piclas-db literature unwant KEY')
            wanted.drop(store, args.arguments[0])
            print(f'{args.arguments[0]}: removed from the wanted list')
        elif args.action == 'wanted':
            entries = wanted.load(store)
            print('\n'.join(wanted.describe(entries)) if entries else 'No papers wanted')
        else:
            print('\n'.join(literature_table(store, args.arguments)))
    except (LiteratureError, GitError, config.ConfigError, wanted.WantedError) as e:
        print(f'ERROR: {e}')
        return 1
    return 0

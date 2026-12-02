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
"""The steps of a review, explained, for one stored extraction (literature checklist): on the terminal, or as Markdown with check
boxes for a GitLab issue that is assigned to a reviewer. What to check depends on the kind of extraction: a rate table (read from
the text layer, or entered by hand with double entry), the raw copy of a table, a data series, a fit formula."""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
from dataclasses import dataclass, field

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.store import StoreEntry
# ==================================================================================================================================


@dataclass
class Step:
    title: str
    explanation: str
    commands: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)  # each a box to tick


def kind(record: dict) -> str:
    if record.get('raw_table'):
        return 'raw copy'
    if record.get('rate_table'):
        return 'rate table (entered by hand)' if record.get('method') == 'manual' else 'rate table'
    if record.get('parameter_table'):
        return 'parameter table'
    if record.get('formula'):
        return 'fit formula'
    return 'data series'


def where(record: dict) -> str:
    source = record.get('source') or {}
    return ', '.join(f'{label} {source[label]}' for label in ('page', 'table', 'figure', 'equation') if source.get(label))


def steps(entry: StoreEntry, paper: StoreEntry | None) -> list[Step]:
    """The review of one extraction, step by step"""
    record = entry.meta.get('extraction') or {}
    dataset = str(entry.meta.get('dataset'))
    name = f'{dataset}@{str(entry.meta.get("sha256"))[:8]}'
    folder = f'review/{dataset}'
    local = f'{folder}/{dataset.rpartition("/")[2]}.extraction.yaml'
    what = kind(record)
    paper_file = f'literature/{dataset.partition("/")[0]}/{paper.path.name}' if paper else '(the paper is not in your store: piclas-db fetch)'
    result: list[Step] = [
        Step(
            'Get the current store',
            'The extraction and the paper are in the private store. Update your clone, so that you review the version stored here.',
            ['piclas-db fetch', f'piclas-db literature list {dataset.partition("/")[0]}'],
            [f'`{name}` is listed as pending'],
        ),
        Step(
            'Check the extraction out into a working folder',
            'Copies the stored table and its record into a folder of your own (nothing in the store changes) and prints the path of the paper. Open the paper there, at the place named below.',
            [f'piclas-db literature checkout {name} -o {folder}'],
            [f'paper opened at {where(record)} ({paper_file})'],
        ),
    ]
    notes = [str(note) for note in record.get('notes') or []]
    if notes:
        result.append(
            Step(
                'Read the decisions made during the extraction',
                'The record notes every decision: misprints corrected or kept, rows left out, units set by hand, how the double entry went. Each must be justified by the page; ask in the issue if one is not clear.',
                [f'grep -A{len(notes) + 1} "^notes:" {local}'],
                [f'decision understood and justified: {note}' for note in notes],
            )
        )
    if what.startswith('rate table'):
        unit = ((record.get('columns') or {}).get('rate') or {}).get('unit')
        model = ((record.get('quantity') or {}).get('assignment') or {}).get('chemistry_model')
        result.append(
            Step(
                'Compare every row with the page',
                'The dry run lists every row as piclas-db understands it: the reaction, the third body, C as printed and converted, n, '
                'T_d and T_x. Go through the table on the page row by row. Exponents of C are the most frequent error (21 and 22, 15 and 17 '
                'look alike in a scan); a third-body block (M = N, O, ...) gives one row per rate.',
                [f'piclas-db literature add -n {local}'],
                [
                    'number of reactions and rows as on the page (radiative recombination, hν, is not entered)',
                    'every reaction (reactants, products, charges: one + per charge, e- for the electron)',
                    'every third body (or class: molecules, atoms, all)',
                    'every C: mantissa and exponent',
                    'every n with its sign, every T_d, every T_x (T, Ta, Tv, Te as printed)',
                    f'unit of C `{unit}` as stated in the table (caption or header)',
                    f'chemistry model `{model}` (none if no model cites the paper directly)',
                ],
            )
        )
        if what == 'rate table (entered by hand)':
            result.append(
                Step(
                    'Check the double entry',
                    'A table entered by hand from a scan is checked by a second, independent reading. The notes must say against which '
                    'reading it was compared and that the readings agree; the comparison is repeated here.',
                    [f'piclas-db literature compare {local} <second reading: notes/second-readings/.../{dataset.rpartition("/")[2]}.extraction.yaml>'],
                    ['the notes name the second reading', '`literature compare` reports that the two readings agree'],
                )
            )
        result.append(
            Step(
                'Compare with the database and look at the picture',
                'Each row is compared with the reaction the chemistry model uses for its third body. Red values are differences: either a '
                'known finding (findings.md, A16-A22) or something to look up on the page again. The picture (one page per reaction) shows '
                'k(T_x) and, below, the ratio database/paper.',
                [f'piclas-db literature add -n {local} --compare <SpeciesDatabase.h5>', f'xdg-open {local.replace(".extraction.yaml", ".check.pdf")}'],
                ['every red row is a known finding or explained in the notes', 'no row differs because of a reading error'],
            )
        )
    elif what == 'raw copy':
        result.append(
            Step(
                'Compare the raw copy with the page',
                'The raw copy keeps the table as printed, cell by cell, for reference; builds do not use it. Check that it is the whole table and that nothing was interpreted.',
                [f'column -s, -t < {local.replace(".extraction.yaml", ".csv")} | less'],
                ['header as printed', 'number of rows as on the page (both halves, if the table is printed in two)', 'first, middle and last row as printed'],
            )
        )
    elif what in ('data series', 'fit formula'):
        assignment = (record.get('quantity') or {}).get('assignment') or {}
        energy = (record.get('columns') or {}).get('energy') or {}
        unit = ((record.get('columns') or {}).get('cross_section') or {}).get('unit')
        checks = (
            ['the expression term by term against the equation(s) as printed', 'threshold and validity range as stated in the paper']
            if what == 'fit formula'
            else ['first, last and maximum values as on the page (they are labelled in the picture)', 'no spike in the curve (a misread digit)']
        )
        result.extend(
            (
                Step(
                    'Check the values against the page',
                    'The dry run evaluates the data and draws it into a PDF next to the record, the labelled points with their values as printed (paper units), so that they can be found on the page.',
                    [f'piclas-db literature add -n {local} --compare <SpeciesDatabase.h5>', f'xdg-open {local.replace(".extraction.yaml", ".check.pdf")}'],
                    checks,
                ),
                Step(
                    'Check units, energy frame and assignment',
                    'A wrong power of ten in the unit shifts the whole curve; a laboratory energy must be converted to the collision energy PICLas '
                    'uses (it needs the masses). The assignment decides where the data goes in the database.',
                    [f'grep -B2 -A12 "^columns:" {local}'],
                    [
                        f'unit of the cross section `{unit}` as printed (watch for a garbled power of ten)',
                        f'energy unit `{energy.get("unit")}` and frame `{energy.get("frame")}`' + (f' (masses {energy.get("mass_amu")} / {energy.get("target_mass_amu")} u)' if energy.get('frame') == 'lab' else ''),
                        f'assignment: pair `{assignment.get("pair")}`, kind `{assignment.get("kind")}`, key `{assignment.get("key")}`',
                        'the picture: the curve of the database (if drawn) agrees, or the difference is a known finding (e.g. A1: energy frame)',
                    ],
                ),
            )
        )
    result.append(
        Step(
            'Decide',
            'Approve if every box above is ticked. Otherwise reject, naming the row or value and what the page shows; the author corrects the extraction and stores a new version, which gets a review of its own.',
            [
                f'piclas-db literature review {name} --approve --notes "checked against {where(record)}: <what you checked>"',
                f'piclas-db literature review {name} --reject --notes "<row or value>: the page shows <...>"',
                'piclas-db push',
            ],
            ['approved or rejected with notes', 'pushed (then close this issue, or leave a comment for the author)'],
        )
    )
    return result


def header(entry: StoreEntry, paper: StoreEntry | None) -> list[str]:
    record = entry.meta.get('extraction') or {}
    source = record.get('source') or {}
    created = record.get('created') or {}
    doi = source.get('doi')
    return [
        f'Extraction: {entry.meta.get("dataset")}@{str(entry.meta.get("sha256"))[:8]} ({kind(record)}, {(record.get("result") or {}).get("rows")} rows, method {record.get("method")})',
        f'Paper: {source.get("reference")}' + (f' (https://doi.org/{doi})' if doi else ''),
        f'Where: {where(record)}' + (f' ({paper.path.name} in the store)' if paper else ''),
        f'Made by {created.get("by")} on {str(created.get("date"))[:10]} with {created.get("tool")}',
    ]


def terminal(entry: StoreEntry, paper: StoreEntry | None) -> str:
    """The review steps for the terminal (colors: common/style.py)"""
    from piclas_db.common.style import styled  # noqa: PLC0415

    lines = [styled(line, 'heading' if index == 0 else 'quiet') for index, line in enumerate(header(entry, paper))]
    for number, step in enumerate(steps(entry, paper), start=1):
        lines += ['', styled(f'{number}. {step.title}', 'heading'), *[f'   {text}' for text in wrap(step.explanation)]]
        lines += ['   ' + styled(command, 'command') for command in step.commands]
        lines += [f'   ☐ {check}' for check in step.checks]
    return '\n'.join(lines)


def markdown(entry: StoreEntry, paper: StoreEntry | None) -> str:
    """The review steps as the body of a GitLab issue: explanations, commands in code blocks, check boxes"""
    head = header(entry, paper)
    lines = [f'## Review: {entry.meta.get("dataset")}', '', *[f'* {line}' for line in head[1:]], '', head[0], '']
    for number, step in enumerate(steps(entry, paper), start=1):
        lines += [f'### {number}. {step.title}', '', step.explanation, '']
        if step.commands:
            lines += ['```bash', *step.commands, '```', '']
        lines += [f'- [ ] {check}' for check in step.checks] + ['']
    lines.append('_Made with `piclas-db literature checklist --markdown`._')
    return '\n'.join(lines) + '\n'


def wrap(text: str, width: int = 120) -> list[str]:
    import textwrap  # noqa: PLC0415

    return textwrap.wrap(text, width)

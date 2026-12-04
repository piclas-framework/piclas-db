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
"""Where each item of a rebuilt file comes from: the terminal overview of `rebuild`

An item is a species attribute or level dataset, a cross-section dataset, a reaction, a diffusion set or a surface entry. Its
origin is one of

* store    taken from an original file in the store (LXCat, NIST ASD, ATcT, a rate table, a species table, CCCBDB, NIST-JANAF)
* derived  computed by piclas-db from other values (SymmetryFactor from the formula, MassIC by composition, Ediss_eV from ATcT
           heats of formation, QK reactions)
* copied   taken over from the old file: no source in the store gives it

What the build made (before the copy from the old file) is store or derived; the source of each is read from the references
piclas-db writes itself.
"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import re
import shutil
from collections import Counter
from dataclasses import dataclass
from typing import Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.common.style import rule, styled
from piclas_db.common.table import Row, paint, render, use_color
from piclas_db.model import Database, Species
from piclas_db.recipe import Recipe
# ==================================================================================================================================

ORIGINS = ('store', 'derived', 'copied')
COLORS = {'store': 'green', 'derived': 'cyan', 'copied': 'yellow'}
GROUPS = ('Species', 'Cross-Sections', 'Reactions', 'Diffusion', 'Surface-Chemistry')
LEVELS = ('ElectronicLevel', 'VibrationalLevel')
Key = tuple[str, str, str]  # group, owner (species, collision pair, reaction, ...), item


@dataclass
class Item:
    group: str
    owner: str
    name: str
    origin: str  # store, derived, copied
    source: str  # short name of the source, e.g. 'ATcT 1.228', 'LXCat Phelps', 'Park 1993'; empty for copied items


def keys(database: Database) -> set[Key]:
    """Every item of a database"""
    found: set[Key] = set()
    for name, species in database.species.items():
        found |= {('Species', name, attribute) for attribute in species.attributes}
        if species.electronic_levels is not None or species.electronic_placeholder:
            found.add(('Species', name, 'ElectronicLevel'))
        if species.vibrational_levels is not None:
            found.add(('Species', name, 'VibrationalLevel'))
    for name, pair in database.collision_pairs.items():
        found |= {('Cross-Sections', name, (f'{xsec.group}/' if xsec.group else '') + xsec.key) for xsec in pair.cross_sections}
    found |= {('Reactions', name, name) for name in database.reactions}
    found |= {('Diffusion', diffusion.pair, diffusion.database) for diffusion in database.diffusion}
    found |= {('Surface-Chemistry', name, name) for name in database.surface}
    return found


# ----------------------------------------------------------------------------------------------------------------------------------
# Short names of the sources, from the references piclas-db writes
# ----------------------------------------------------------------------------------------------------------------------------------
def short_citation(text: str) -> str:
    """'G. A. Bird, Molecular Gas Dynamics ..., 1994, Table A1, row CH4' -> 'Bird 1994 A1'; databases by their name"""
    if 'Computational Chemistry Comparison' in text:
        return 'NIST CCCBDB'
    if 'JANAF' in text:
        return 'NIST-JANAF'
    if 'Atomic Spectra Database' in text:
        return 'NIST ASD'
    author = re.match(r'\s*(?:[A-Z]\.\s*)*([A-Za-zÀ-ž\'-]+)', text)
    year = re.search(r'\b(1[89]\d\d|20\d\d)\b', text)
    table = re.search(r'\bTable\s+([A-Z]?\d[\w.]*)', text)
    name = author.group(1).capitalize() if author else text.split(',', maxsplit=1)[0][:24]
    return ' '.join(filter(None, [name, year.group(1) if year else '', table.group(1) if table else '']))


def species_sources(species: Species) -> dict[str, tuple[str, str]]:
    """Origin and source per attribute of a built species, from its reference ('names: source; ATcT ... (...): names; ...')"""
    found: dict[str, tuple[str, str]] = {}
    built = re.split(r';\s*old file \(', species.provenance.reference or '', maxsplit=1)[0]  # the old file's reference (copy) is not a source
    for segment in filter(None, (part.strip() for part in re.split(r';\s+(?=[A-Za-z])', built))):
        atct = re.match(r'ATcT (\S+) \(.*\): ([\w-]+(?:, [\w-]+)*)$', segment)  # ATcT 1.228 (74-82-8*0, CH4 (g)): HeatOfFormation_K, MassIC
        if atct:
            found |= {name.strip(): ('store', f'ATcT {atct.group(1)}') for name in atct.group(2).split(',')}
            continue
        if segment.startswith('NIST Atomic Spectra Database'):
            found['ElectronicLevel'] = ('store', 'NIST ASD')
            continue
        names, colon, text = segment.partition(': ')
        if not colon or not re.fullmatch(r'[\w-]+(, [\w-]+)*', names):
            continue
        if text.startswith('from the formula'):
            origin, source = 'derived', 'formula'
        elif text.startswith('from the name'):
            origin, source = 'derived', 'name'
        elif text.startswith('by composition'):
            origin, source = 'derived', 'composition'
        elif text.startswith('D0 of'):
            origin, source = 'derived', 'ATcT D0'
        else:
            origin, source = 'store', short_citation(text)
        found |= {name.strip(): (origin, source) for name in names.split(',')}
    return found


def cross_section_source(reference: Optional[str], extra: dict) -> str:
    """'LXCat Phelps', 'Yoon 2008', ... from the reference or the store file of a cross-section"""
    lxcat = re.match(r'\s*(.+?)\s+database,\s*www\.lxcat\.net', reference or '', re.IGNORECASE)
    if lxcat:
        return f'LXCat {lxcat.group(1)}'
    stored = str(extra.get('* Source') or '')
    paper = re.search(r'literature/([a-z-]+)-(\d{4})', stored)
    if paper:
        return f'{paper.group(1).replace("-", " ").title()} {paper.group(2)}'
    return short_citation(reference) if reference else 'store'


def reaction_source(name: str, recipe: Recipe) -> tuple[str, str]:
    spec = recipe.reaction_specs.get(name)
    if spec is None:
        return 'store', 'recipe'
    if spec.rates is not None:
        paper = re.match(r'literature/([a-z-]+)-(\d{4})', str(spec.rates))
        return 'store', f'{paper.group(1).replace("-", " ").title()} {paper.group(2)}' if paper else str(spec.rates)
    if spec.model != 'TCE':
        return 'derived', f'{spec.model} (from the species data)'
    return 'copied', ''  # arrhenius in the recipe, 'source unknown': the old file's values


def classify(database: Database, built: set[Key], recipe: Recipe) -> list[Item]:
    """Origin and source of every item of the rebuilt file; built: the items before the copy from the old file"""
    items = []
    sources = {name: species_sources(species) for name, species in database.species.items()}
    for group, owner, name in sorted(keys(database)):
        if (group, owner, name) not in built:
            items.append(Item(group, owner, name, 'copied', ''))
        elif group == 'Species':
            origin, source = sources.get(owner, {}).get(name, ('store', 'recipe'))
            items.append(Item(group, owner, name, origin, source))
        elif group == 'Cross-Sections':
            pair = database.collision_pairs[owner]
            xsec = next(x for x in pair.cross_sections if (f'{x.group}/' if x.group else '') + x.key == name)
            items.append(Item(group, owner, name, 'store', cross_section_source(xsec.provenance.reference or pair.provenance.reference, xsec.provenance.extra)))
        elif group == 'Reactions':
            origin, source = reaction_source(name, recipe)
            items.append(Item(group, owner, name, origin, source))
        elif group == 'Diffusion':
            diffusion = next(item for item in database.diffusion if (item.pair, item.database) == (owner, name))
            version = re.match(r'(BOLSIG\+ \S+)', diffusion.provenance.reference or '')
            items.append(Item(group, owner, name, 'store', f'{version.group(1) if version else "BOLSIG+"} ({name})'))
        else:
            items.append(Item(group, owner, name, 'store', 'store'))
    return items


# ----------------------------------------------------------------------------------------------------------------------------------
# Terminal
# ----------------------------------------------------------------------------------------------------------------------------------
BAR = 24  # characters of the bar in the overview
PLACEHOLDER = '\ue000' * BAR  # private-use characters (no blank: wrapping would strip it): the bar's cell while rendering


def bar(counts: Counter, total: int, color: bool) -> str:
    """'██████████░░░░' in the colors of the origins, proportional to the counts"""
    if not total:
        return ''
    sizes = [round(BAR * counts[origin] / total) for origin in ORIGINS]
    sizes[sizes.index(max(sizes))] += BAR - sum(sizes)  # rounding: the bar always has its full length
    return ''.join(paint(('█' if origin != 'copied' else '▒') * size, COLORS[origin], color) for origin, size in zip(ORIGINS, sizes, strict=True))


def percent(part: int, total: int) -> str:
    return f'{100.0 * part / total:.0f} %' if total else ''


def legend(entries: list[tuple[str, Optional[str], str]], width: Optional[int] = None) -> list[str]:
    """Legend lines below a table: (sample, color, meaning) entries, the sample in its color, the meaning dim; wrapped to the width"""
    color = use_color()
    width = width or min(shutil.get_terminal_size((160, 24)).columns, 200)
    lines, line, length = [], '  ', 2
    for sample, tint, meaning in entries:
        size = len(sample) + 1 + len(meaning)
        if length > 2 and length + 3 + size > width:
            lines.append(line)
            line, length = '  ', 2
        line += ('   ' if length > 2 else '') + paint(sample, tint, color) + ' ' + paint(meaning, 'dim', color)
        length += (3 if length > 2 else 0) + size
    return [*lines, line]


ORIGIN_LEGEND: list[tuple[str, Optional[str], str]] = [
    ('green', 'green', 'from an original file in the store'),
    ('cyan', 'cyan', 'derived by piclas-db (formula, name, composition, ATcT D0, QK)'),
    ('yellow', 'yellow', 'copied from the old file (no source in the store)'),
]


def overview(items: list[Item], width: Optional[int] = None) -> list[str]:
    """One row per top-level group: items from the store, derived, copied, with a bar and the percentages"""
    color = use_color()
    rows, bars = [], []
    totals: Counter = Counter()
    for group in [*GROUPS, 'all']:
        counts = Counter(item.origin for item in items if group in (item.group, 'all'))
        total = sum(counts.values())
        if not total:
            continue
        if group != 'all':
            totals += counts
        cells = [
            'all' if group == 'all' else f'/{group}',
            str(total),
            str(counts['store']),
            str(counts['derived']),
            str(counts['copied']),
            PLACEHOLDER,
            percent(counts['store'] + counts['derived'], total),
            percent(counts['copied'], total),
        ]
        rows.append(Row(cells, colors=['bold', 'bold' if group == 'all' else None, 'green', 'cyan', 'yellow', None, 'green', 'yellow'], group_start=group == 'all'))
        bars.append(bar(counts, total, color))
    headers = ['Group', 'Items', 'From the\nstore', 'Derived', 'Copied\n(old file)', 'Share', 'Rebuilt', 'Copied']
    lines = render(headers, rows, width=width, align_right=(1, 2, 3, 4, 6, 7), color=color, shrinkable=[])
    painted = iter(bars)
    key = legend(
        [('█', 'green', 'from an original file in the store'), ('█', 'cyan', 'derived by piclas-db (formula, name, composition, ATcT D0, QK)'), ('▒', 'yellow', 'copied from the old file (no source in the store)')], width
    )
    key += legend([('Items', 'bold', 'species attributes and level datasets, cross-sections, reactions, diffusion sets, surface entries'), ('Rebuilt', 'green', '= (from the store + derived) / items')], width)
    return [*(line.replace(PLACEHOLDER, next(painted)) if PLACEHOLDER in line else line for line in lines), *key]


def names_pattern(items: list[Item]) -> str:
    """A pattern of the attribute names of the items (whole words), for coloring them inside a cell; matches nothing without items"""
    names = sorted({item.name for item in items}, key=len, reverse=True)
    return r'(?<![\w-])(?:' + '|'.join(re.escape(name) for name in names) + r')(?![\w-])' if names else r'(?!)'


def joined_sources(items: list[Item]) -> str:
    """'ATcT 1.228: HeatOfFormation_K, MassIC' and 'NIST ASD: ElectronicLevel', one line per source"""
    by_source: dict[str, list[str]] = {}
    for item in items:
        by_source.setdefault(item.source, []).append(item.name)
    return '\n'.join(f'{source}: {", ".join(names)}' for source, names in by_source.items())


def counted_sources(items: list[Item]) -> str:
    """'LXCat Phelps ×25' and 'Yoon 2008 ×4', one line per source"""
    counts = Counter(item.source for item in items)
    return '\n'.join(f'{source} ×{count}' if count > 1 else source for source, count in counts.items())


def details(items: list[Item], width: Optional[int] = None) -> list[str]:
    """Per group a table of where the items come from: species one row per species (source: attributes), cross-sections one row
    per collision pair, reactions one row per source"""
    color = use_color()
    width = width or min(shutil.get_terminal_size((160, 24)).columns, 200)
    out = []
    species = sorted({item.owner for item in items if item.group == 'Species'})
    if species:
        rows = []
        for name in species:
            own = [item for item in items if item.group == 'Species' and item.owner == name]
            parts = {origin: [item for item in own if item.origin == origin] for origin in ORIGINS}
            copied = ', '.join(item.name for item in parts['copied'])
            rows.append(
                Row(
                    [name, joined_sources(parts['store']), joined_sources(parts['derived']), copied, percent(len(parts['store']) + len(parts['derived']), len(own))],
                    colors=['bold', 'dim', 'dim', 'yellow', None],  # the sources grey, the attributes in the color of their origin
                    marks={1: names_pattern(parts['store']), 2: names_pattern(parts['derived'])},
                    mark_colors={1: 'green', 2: 'cyan'},
                )
            )
        out += [
            '',
            rule('/Species', width, heavy=True),
            *render(['Species', 'From the store\n(source: attributes)', 'Derived', 'Copied from the old file', 'Rebuilt'], rows, width=width, shrinkable=[1, 2, 3], align_right=(4,), color=color),
            *legend([*ORIGIN_LEGEND, ('Rebuilt', None, "share of the species' attributes and levels not copied")], width),
            *legend(
                [
                    ('source:', 'dim', 'grey, its attributes in the color of their origin;'),
                    ('ATcT', None, 'Active Thermochemical Tables,'),
                    ('NIST ASD', None, 'Atomic Spectra Database,'),
                    ('Bird 1994 A1', None, 'book or paper and its table,'),
                    ('Huber 1979', None, 'Huber & Herzberg,'),
                    ('name, formula', None, 'from the species name'),
                ],
                width,
            ),
        ]
    pairs = sorted({item.owner for item in items if item.group == 'Cross-Sections'})
    if pairs:
        rows = []
        for name in pairs:
            own = [item for item in items if item.group == 'Cross-Sections' and item.owner == name]
            copied = [item.name for item in own if item.origin == 'copied']
            rows.append(
                Row([name, str(len(own)), counted_sources([item for item in own if item.origin != 'copied']), ', '.join(copied), percent(len(own) - len(copied), len(own))], colors=['bold', None, 'green', 'yellow', None])
            )
        out += [
            '',
            rule('/Cross-Sections', width, heavy=True),
            *render(['Collision pair', 'Datasets', 'From the store', 'Copied from the old file', 'Rebuilt'], rows, width=width, shrinkable=[2, 3], align_right=(1, 4), color=color),
            *legend([ORIGIN_LEGEND[0], ORIGIN_LEGEND[2], ('×n', None, 'n datasets from this source'), ('Rebuilt', None, "share of the pair's datasets not copied")], width),
        ]
    diffusion = [item for item in items if item.group == 'Diffusion']
    if diffusion:
        rows = [
            Row(
                [f'{item.owner}/{item.name}', item.source or '', 'rebuilt' if item.origin != 'copied' else 'copied'],
                colors=['bold', 'green' if item.origin != 'copied' else None, 'green' if item.origin != 'copied' else 'yellow'],
            )
            for item in diffusion
        ]
        out += ['', rule('/Diffusion-Coefficients', width, heavy=True), *render(['Set', 'Source', ''], rows, width=width, shrinkable=[1], color=color)]
        out += legend([('BOLSIG+', 'green', 'computed by piclas-db with BOLSIG+ from the stored cross-sections (result in the store)'), ('copied', 'yellow', 'no BOLSIG+ result: piclas-db guide, BOLSIG+')], width)
    reactions = [item for item in items if item.group == 'Reactions']
    if reactions:
        rows = []
        for source, count in Counter((item.origin, item.source) for item in reactions).most_common():
            origin, name = source
            label = name or 'source unknown (the old file\'s values)'
            examples = [item.name for item in reactions if (item.origin, item.source) == source]
            shown = ', '.join(examples[:3]) + (f', … ({len(examples) - 3} more)' if len(examples) > 3 else '')
            rows.append(Row([label, origin, str(count), shown], colors=[COLORS[origin], COLORS[origin], None, 'dim']))
        out += ['', rule('/Reactions', width, heavy=True), *render(['Source', 'Origin', 'Reactions', 'Examples'], rows, width=width, shrinkable=[3], align_right=(2,), color=color)]
        out += legend(
            [
                ('store', 'green', 'Arrhenius parameters from a rate table in the store (the paper)'),
                ('derived', 'cyan', 'QK: rate from the species data'),
                ('copied', 'yellow', "in no stored table: the old file's parameters"),
            ],
            width,
        )
    return out


def notes_section(lines: list[tuple[str, str, str]], width: Optional[int] = None) -> list[str]:
    """Notes of the rebuild as marked lines: (kind, text, role), e.g. ('identified', '...', 'check')"""
    if not lines:
        return []
    width = width or min(shutil.get_terminal_size((160, 24)).columns, 200)
    marks = {'ok': '✓', 'check': '!', 'error': '✗', 'quiet': '·'}
    out = ['', rule('Notes', width, heavy=True)]
    for kind, text, role in lines:
        out.append(styled(f'  {marks.get(role, "·")} {kind:<12s}', role) + ' ' + text)
    out += legend([('✓', 'green', 'as expected'), ('!', 'yellow', 'look at it: a decision to make or a changed source'), ('·', 'dim', 'information')], width)
    out += legend(
        [
            ('identified', None, 'old dataset matched by threshold (LXCat changed its text)'),
            ('regrouped', None, 'rebuilt under another name, the old one not copied'),
            ('dissociation', None, 'Ediss_eV from the ATcT channels'),
            ('diffusion', None, 'transport data computed with BOLSIG+: the guide to rebuild them'),
        ],
        width,
    )
    return out


# ----------------------------------------------------------------------------------------------------------------------------------
# Sources of the values that differ (comparison with the old file)
# ----------------------------------------------------------------------------------------------------------------------------------
def item_key(path: str, attribute: str = '') -> Optional[Key]:
    """The item of a path of the comparison: /Species/C2 + CharaTempRot, /Species/Ar/ElectronicLevel, /Reactions/<name>,
    /Cross-Sections/<pair>/<group>/<key>"""
    parts = path.strip('/').split('/')
    if parts[0] == 'Species' and len(parts) >= 2:
        return 'Species', parts[1], parts[2] if len(parts) > 2 else attribute
    if parts[0] == 'Reactions' and len(parts) >= 2:
        return 'Reactions', parts[1], parts[1]
    if parts[0] == 'Diffusion-Coefficients' and len(parts) >= 3:
        return 'Diffusion', parts[1], parts[2]
    if parts[0] == 'Cross-Sections' and len(parts) >= 3:
        return 'Cross-Sections', parts[1], '/'.join(parts[2:])
    return None


def letters(text: str) -> str:
    return re.sub(r'[^a-z]', '', text.lower())


def old_species_source(reference: Optional[str], attribute: str) -> str:
    """What the reference of a species in an old file names for an attribute ('HeatOfFormation: ATcT 1.130; Moments of Inertia
    [kg * m^2]: Computational Chemistry ... December 17, 2024' -> HeatOfFormation_K: 'ATcT 1.130', MomentOfInertia: 'NIST
    CCCBDB'); empty if it names nothing for it"""
    import difflib  # noqa: PLC0415

    wanted = letters(attribute.removesuffix('_K').removesuffix('_eV'))
    for segment in re.split(r';\s*', reference or ''):
        label, colon, text = segment.partition(':')
        if not colon or not text.strip():
            continue
        name = letters(re.sub(r'\[.*?\]', '', label))
        if name.startswith(wanted) or difflib.SequenceMatcher(None, wanted, name[: len(wanted) + 2]).ratio() >= 0.85:
            text = text.strip()
            atct = re.match(r'(ATcT\s+[\d.]+)', text)
            return atct.group(1) if atct else text if len(text) <= 20 and not re.search(r'\d{4}', text) else short_citation(text)
    return ''


def sources_of(path: str, attribute: str, items: dict[Key, Item], old: Database) -> tuple[str, str]:
    """(source of the old value, source of the rebuilt value) of a difference; empty where nothing names one"""
    key = item_key(path, attribute)
    if key is None:
        return '', ''
    item = items.get(key)
    rebuilt = '' if item is None else 'old file (copied)' if item.origin == 'copied' else item.source
    group, owner, name = key
    previous = ''
    if group == 'Species' and owner in old.species:
        previous = old_species_source(old.species[owner].provenance.reference, name)
    elif group == 'Cross-Sections' and owner in old.collision_pairs:
        pair = old.collision_pairs[owner]
        xsec = next((x for x in pair.cross_sections if (f'{x.group}/' if x.group else '') + x.key == name), None)
        if xsec is not None and (xsec.provenance.reference or pair.provenance.reference):
            previous = cross_section_source(xsec.provenance.reference or pair.provenance.reference, {})
    return previous, rebuilt

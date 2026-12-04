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
import copy
import pathlib
import shutil
from collections import Counter
from collections.abc import Callable
from typing import Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import yaml

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db import provenance, rates, rebuild_report
from piclas_db.build import BuildError, build
from piclas_db.compare import Difference, compare
from piclas_db.git import GitError
from piclas_db.guide import guide
from piclas_db.model import CollisionPair, CrossSection, Database
from piclas_db.readers import DatabaseReadError, read_database
from piclas_db.rebuild import Derivation, derive, lxcat_header, recipe_yaml, without_type
from piclas_db.recipe import RecipeError, parse_recipe
from piclas_db.resolve import Origin, Requirement, resolve
from piclas_db.common.style import rule, styled
from piclas_db.common.table import Row, render, use_color
from piclas_db.store import Store
from piclas_db.writer import write_database
# ==================================================================================================================================


EXCITATION_GROUPS = ('ROTATION', 'VIBRATION', 'ELECTRONIC')


def lxcat_process(xsec: CrossSection) -> Optional[tuple[str, str]]:
    """LXCat species and process of a cross-section (from its stored header), spelling of TXT and XML alike, without the type after
    the last comma (Phelps N2(W3): 'Vibrational Excitation' in 2020, 'Excitation' now); None without header"""
    header = lxcat_header(xsec)
    if not header.get('SPECIES') or not header.get('PROCESS'):
        return None
    return header['SPECIES'].replace(' ', ''), without_type(header['PROCESS'])


def regrouped_as(xsec: CrossSection, pair: CollisionPair) -> Optional[CrossSection]:
    """The rebuilt cross-section of the same LXCat process under another excitation group (e.g. the old file's VIBRATION/7.35, an
    electronic excitation N2(B3), rebuilt as ELECTRONIC/7.35); copying the old one too would make PICLas count the process twice"""
    process = lxcat_process(xsec)
    if xsec.group not in EXCITATION_GROUPS or process is None:
        return None
    return next((other for other in pair.cross_sections if other.group in EXCITATION_GROUPS and other.group != xsec.group and lxcat_process(other) == process), None)


def reordered_as(xsec: CrossSection, pair: CollisionPair) -> Optional[CrossSection]:
    """The rebuilt reaction cross-section with the same products in another order (old files: electron-electron-ArIon1, piclas-db:
    ArIon1-electron-electron); copying the old one too would keep the reaction twice"""
    if xsec.group != 'REACTION':
        return None
    products = sorted(xsec.key.split('-'))
    return next((other for other in pair.cross_sections if other.group == 'REACTION' and other.key != xsec.key and sorted(other.key.split('-')) == products), None)


def copy_not_rebuilt(old: Database, new: Database, regrouped: Optional[list[str]] = None) -> list[str]:
    """Copy everything that was not rebuilt from original files, so that the new file is complete; returns what was copied.
    Excitations rebuilt under another group are not copied; they are listed in 'regrouped' (old -> new path, the LXCat process)"""
    copied = []
    for name, species in old.species.items():
        rebuilt = name in new.species
        target = new.species.setdefault(name, copy.deepcopy(species))
        if target is species or target.attributes == {} and species.attributes:
            target.attributes = copy.deepcopy(species.attributes)
        elif rebuilt:  # some values from original files (species tables, ATcT): the others from the old file
            missing = [key for key in species.attributes if key not in target.attributes]
            for key in missing:
                target.attributes[key] = copy.deepcopy(species.attributes[key])
            if missing:
                copied.append(f'/Species/{name}: {", ".join(missing)}')
            if missing and target.provenance.reference and species.provenance.reference and species.provenance.reference not in target.provenance.reference:
                target.provenance.reference = f'{target.provenance.reference}; old file ({", ".join(missing)}): {species.provenance.reference}'
        if target.electronic_levels is None and (species.electronic_levels is not None or species.electronic_placeholder):
            target.electronic_levels, target.electronic_placeholder = copy.deepcopy(species.electronic_levels), species.electronic_placeholder
            copied.append(f'/Species/{name}/ElectronicLevel')
        if target.vibrational_levels is None and species.vibrational_levels is not None:
            target.vibrational_levels = copy.deepcopy(species.vibrational_levels)
            copied.append(f'/Species/{name}/VibrationalLevel')
        if not target.provenance.reference and species.provenance.reference:
            target.provenance = copy.deepcopy(species.provenance)
    for name, pair in old.collision_pairs.items():
        target_pair = new.collision_pairs.setdefault(name, CollisionPair(name=name, provenance=copy.deepcopy(pair.provenance)))
        present = {(xsec.group, xsec.key) for xsec in target_pair.cross_sections}
        kinds = {xsec.kind for xsec in target_pair.cross_sections}
        for xsec in pair.cross_sections:
            if (xsec.group, xsec.key) not in present and not (xsec.group is None and xsec.kind in kinds):
                other = regrouped_as(xsec, target_pair)
                if other is not None:
                    if regrouped is not None:
                        header = lxcat_header(xsec)
                        regrouped.append(f'/Cross-Sections/{name}/{xsec.group}/{xsec.key} -> {other.group}/{other.key} ({header["PROCESS"]})')
                    continue
                other = reordered_as(xsec, target_pair)
                if other is not None:
                    if regrouped is not None:
                        regrouped.append(f'/Cross-Sections/{name}/REACTION/{xsec.key} -> REACTION/{other.key} (the same products in another order)')
                    continue
                target_pair.cross_sections.append(copy.deepcopy(xsec))
                copied.append(f'/Cross-Sections/{name}/' + (f'{xsec.group}/' if xsec.group else '') + xsec.key)
    missing_reactions = [name for name in old.reactions if name not in new.reactions]
    for name in missing_reactions:
        new.reactions[name] = copy.deepcopy(old.reactions[name])
    new.surface.update(copy.deepcopy(old.surface))
    built_sets = {(diffusion.pair, diffusion.database) for diffusion in new.diffusion}  # rebuilt from BOLSIG+ results
    new.diffusion += [copy.deepcopy(diffusion) for diffusion in old.diffusion if (diffusion.pair, diffusion.database) not in built_sets]
    for key, value in old.attributes.items():
        new.attributes.setdefault(key, copy.deepcopy(value))
    if missing_reactions:
        copied.append(f'{len(missing_reactions)} reaction(s)')
    copied += [f'/Diffusion-Coefficients/{diffusion.pair}/{diffusion.database}' for diffusion in old.diffusion if (diffusion.pair, diffusion.database) not in built_sets]
    if old.surface:
        copied.append('surface data')
    return copied


CHANGE_COLORS = {'only in A': 'red', 'only in B': 'green', 'numerically different': 'yellow', 'attributes differ': None, 'scaled': 'yellow', 'different structure': 'red', 'renamed': 'cyan'}


def original_files(resolutions: list) -> str:
    """'Original files: 115 (store 115): atct 41, cccbdb 6, literature 25, lxcat 7, nist-asd 19, ...' (one line)"""
    by_origin = Counter(resolution.origin.value for resolution in resolutions)
    by_provider = Counter(resolution.requirement.provider for resolution in resolutions)
    origins = ', '.join(f'{origin} {count}' for origin, count in sorted(by_origin.items()))
    providers = ', '.join(f'{provider} {count}' for provider, count in sorted(by_provider.items()))
    return f'Original files: {len(resolutions)} ({origins}): ' + styled(providers, 'value')


def relative_role(relative: Optional[float]) -> Optional[str]:
    """Color of a relative difference: dim below 0.1 %, yellow below 1 %, red above"""
    if relative is None:
        return None
    return 'dim' if abs(relative) < 1.0e-3 else 'yellow' if abs(relative) < 1.0e-2 else 'red'


def levels_table(levels: list[Difference], width: int, sources: Callable[[str, str], tuple[str, str]]) -> list[str]:
    """Electronic levels that differ, one row per species: number of levels, energies only in one file, sums of degeneracies, the
    energies (a common factor, or how many differ and by how much), degeneracies that differ, the source of the rebuilt levels"""
    color = use_color()
    rows = []
    for difference in sorted(levels, key=lambda item: item.path):
        numbers = difference.levels
        assert numbers is not None
        if numbers.factor is not None:
            energies, tint = f'× {numbers.factor:.8g} (all)', 'yellow'
        elif numbers.energies_differ:
            energies, tint = f'{numbers.energies_differ} differ, max {numbers.max_deviation:.1e}', 'dim'
        else:
            energies, tint = '', None
        degeneracies = ''
        if numbers.first_change is not None:
            energy, value_a, value_b = numbers.first_change
            degeneracies = f'{numbers.degeneracy_changes}: at {energy:.6g} K {value_a:g} → {value_b:g}' + (' …' if numbers.degeneracy_changes > 1 else '')
        elif numbers.ground_a is not None and numbers.ground_b is not None:
            degeneracies = f'lowest level g {numbers.ground_a[0]:g} → {numbers.ground_b[0]:g}'
        name = difference.path.strip('/').split('/')[1]
        cells = [
            name,
            str(numbers.levels_a),
            str(numbers.levels_b),
            str(numbers.only_a),
            str(numbers.only_b),
            f'{numbers.degeneracies_a:g}',
            f'{numbers.degeneracies_b:g}',
            energies,
            degeneracies,
            sources(difference.path, '')[1],
        ]
        rows.append(
            Row(
                cells,
                colors=[
                    'bold',
                    None,
                    'green' if numbers.levels_b > numbers.levels_a else None,
                    'red' if numbers.only_a else 'dim',
                    'green' if numbers.only_b else 'dim',
                    None,
                    None,
                    tint,
                    'yellow' if degeneracies else None,
                    'cyan',
                ],
            )
        )
    headers = ['Species', 'Levels\nA', 'Levels\nB', 'Only\nin A', 'Only\nin B', 'Σ g\nA', 'Σ g\nB', 'Energies\n(B / A)', 'Degeneracies\nthat differ', 'Source of the\nrebuilt levels']
    out = render(headers, rows, width=width, shrinkable=[7, 8, 9], align_right=(1, 2, 3, 4, 5, 6), color=color)
    out += rebuild_report.legend(
        [
            ('A', None, 'old file,'),
            ('B', None, 'rebuilt file;'),
            ('Only in', None, 'energies without a counterpart in the other file (within 2e-5);'),
            ('Σ g', None, 'sum of the degeneracies;'),
            ('× f', 'yellow', 'all energies B = f · A (another cm⁻¹ → K factor);'),
            ('n differ', 'dim', 'energies beyond the tolerance, largest relative deviation;'),
            ('n: at E', 'yellow', 'levels whose degeneracy differs, the first of them'),
        ],
        width,
    )
    return out


def curves_table(curves: list[Difference], width: int, sources: Callable[[str, str], tuple[str, str]]) -> list[str]:
    """Diffusion datasets that differ, one row per dataset: the set, the dataset, the points, the median and largest relative
    deviation and the E/N of the largest, the source of the rebuilt set"""
    color = use_color()
    rows, previous = [], None
    for difference in sorted(curves, key=lambda item: item.path):
        numbers = difference.curve
        assert numbers is not None
        parts = difference.path.strip('/').split('/')
        name = '/'.join(parts[1:3])
        points = f'{numbers.points_a}' if numbers.same_grid else f'{numbers.points_a} / {numbers.points_b}'
        cells = [
            name if name != previous else '',
            parts[-1],
            points,
            f'{100 * numbers.median:.2f} %',
            f'{100 * numbers.largest:+.2f} %',
            f'{numbers.at:.4g}',
            str(numbers.tail or ''),
            sources('/'.join(difference.path.split('/')[:4]), '')[1] if name != previous else '',
        ]
        rows.append(Row(cells, colors=['bold', None, None if numbers.same_grid else 'yellow', relative_role(numbers.median), relative_role(numbers.largest), 'dim', 'dim', 'cyan']))
        previous = name
    out = render(['Set', 'Dataset', 'Points', 'Median', 'Largest', 'at E/N\n(Td)', 'Tail', 'Source of the\nrebuilt set'], rows, width=width, shrinkable=[7], align_right=(2, 3, 4, 5, 6), color=color)
    out += rebuild_report.legend(
        [
            ('Median, Largest', None, 'relative deviation (rebuilt − old) / |old| over the E/N points;'),
            ('Tail', 'dim', 'values below 1e-6 of the largest (onset of the ionization coefficient), not compared;'),
            ('< 0.1 %', 'dim', 'rounding of the old values,'),
            ('< 1 %', 'yellow', 'small,'),
            ('≥ 1 %', 'red', 'large;'),
            ('a / b', 'yellow', 'other E/N grid: rebuilt values interpolated (log-log) onto the old grid'),
        ],
        width,
    )
    return out


def differences_table(differences: list[Difference], width: int, items: Optional[list[rebuild_report.Item]] = None, old: Optional[Database] = None) -> list[str]:
    """The differences in two tables: changes of datasets (only in A or B, numerically different, renamed, ...) with their message,
    then the attribute differences with the old value, the rebuilt value and the relative difference in aligned columns"""
    if not differences:
        return [styled('  identical', 'ok')]
    color = use_color()
    order = list(CHANGE_COLORS)
    attribute = [item for item in differences if item.change.value == 'attributes differ' and (item.value_a or item.value_b)]
    levels = [item for item in differences if item.levels is not None]
    curves = [item for item in differences if item.curve is not None]
    attribute = [item for item in attribute if item not in levels]
    by_key = {(item.group, item.owner, item.name): item for item in items or []}

    def sources(path: str, name: str) -> tuple[str, str]:
        return rebuild_report.sources_of(path, name, by_key, old) if old is not None else ('', '')

    other = [item for item in differences if item not in attribute and item not in levels and item not in curves]
    out: list[str] = []
    if other:
        rows, previous = [], None
        for difference in sorted(other, key=lambda item: (order.index(item.change.value) if item.change.value in order else len(order), item.path)):
            rows.append(
                Row(
                    [
                        difference.change.value if difference.change != previous else '',
                        difference.path,
                        difference.message + (' [different source]' if difference.different_source else ''),
                        ' → '.join(filter(None, sources(difference.path, difference.item))),
                    ],
                    colors=[CHANGE_COLORS.get(difference.change.value), None, 'dim', 'cyan'],
                    group_start=difference.change != previous,
                )
            )
            previous = difference.change
        out += render(['Change', 'Path', 'Detail', 'Source\n(old → rebuilt)'], rows, width=width, shrinkable=[1, 2, 3], color=color)
        out += rebuild_report.legend(
            [
                ('A', None, 'the old file'),
                ('B', None, 'the rebuilt file'),
                ('only in A', 'red', 'not in the rebuilt file'),
                ('only in B', 'green', 'new'),
                ('numerically different', 'yellow', 'other values'),
                ('renamed', 'cyan', 'same data, another name'),
            ],
            width,
        )
    if levels:
        out += ['', styled(f'  {len(levels)} species with other electronic levels', 'heading'), *levels_table(levels, width, sources)]
    if curves:
        out += ['', styled(f'  {len(curves)} diffusion datasets that differ', 'heading'), *curves_table(curves, width, sources)]
    if attribute:
        rows, previous_path = [], None
        for difference in sorted(attribute, key=lambda item: (item.path, item.item)):
            relative = '' if difference.relative is None else f'{difference.relative:+.1e}'
            rows.append(
                Row(
                    [difference.path if difference.path != previous_path else '', difference.item, difference.value_a or '-', difference.value_b or '-', relative, *sources(difference.path, difference.item)],
                    colors=[
                        None,
                        'bold',
                        'dim' if difference.value_a in ('', '-') else None,
                        'green' if difference.value_a in ('', '-') else 'red' if difference.value_b in ('', '-') else None,
                        relative_role(difference.relative),
                        'dim',
                        'cyan',
                    ],
                    group_start=difference.path.split('/')[1:2] != (previous_path or '').split('/')[1:2] and previous_path is not None,
                )
            )
            previous_path = difference.path
        out += [
            '',
            styled(f'  {len(attribute)} attribute differences', 'heading'),
            *render(
                ['Path', 'Attribute', 'Old file', 'Rebuilt file', 'Relative', 'Source of\nthe old value', 'Source of the\nrebuilt value'], rows, width=width, shrinkable=[2, 3, 5, 6], align_right=(2, 3, 4), color=color
            ),
            *rebuild_report.legend(
                [
                    ('Relative', None, '= (rebuilt − old) / |old|:'),
                    ('< 0.1 %', 'dim', 'rounding'),
                    ('< 1 %', 'yellow', 'small'),
                    ('≥ 1 %', 'red', 'large'),
                    ('value', 'green', 'new in the rebuilt file'),
                    ('-', 'dim', 'not in that file'),
                ],
                width,
            ),
            *rebuild_report.legend(
                [('Source', 'cyan', 'of the rebuilt value: as in the tables above (a store file, derived, or copied);'), ('old value', 'dim', "what the old file's reference names for it (empty: nothing)")], width
            ),
        ]
    return out


def explain_species(database: Database, store: Store) -> None:
    """Species attributes compared with the species parameter tables in the store (Bird 1994: dref, Tref, omega, alpha)"""
    from piclas_db import species_tables  # noqa: PLC0415

    tables = species_tables.stored_species_tables(store)
    if not database.species or not tables:
        return
    checks = species_tables.explain_species(database.species, tables)
    print(rule('/Species', min(shutil.get_terminal_size((200, 24)).columns, 200), heavy=True))
    print(styled(f'{len(database.species)} species compared with {len(tables)} species table(s) (h5 = {pathlib.Path(str(database.path)).name})', 'heading'))
    print('\n'.join(styled(line, 'quiet') for line in species_tables.INTRO))
    print('\n'.join(species_tables.terminal(checks, sorted(database.species), tables, min(shutil.get_terminal_size((200, 24)).columns, 200))))
    print(styled(species_tables.summary(checks, sorted(database.species)), 'heading'))
    print()


def species_report(database: Database, store: Store) -> str:
    """/Species for the Markdown report: the comparison with the species tables as in the terminal, without colors, one table"""
    from piclas_db import species_tables  # noqa: PLC0415
    from piclas_db.common.table import COLOR_MODE  # noqa: PLC0415

    tables = species_tables.stored_species_tables(store)
    if not database.species or not tables:
        return ''
    checks = species_tables.explain_species(database.species, tables)
    mode = COLOR_MODE['mode']
    COLOR_MODE['mode'] = 'never'
    try:
        lines = species_tables.terminal(checks, sorted(database.species), tables, 10**6)
    finally:
        COLOR_MODE['mode'] = mode
    intro = ' '.join(species_tables.INTRO)
    return f'\n## Species\n\n{intro}\n\n```\n' + '\n'.join(lines) + '\n```\n\n' + species_tables.summary(checks, sorted(database.species)) + '\n'


def explain_reactions(database: Database, store: Store) -> list:
    """Reactions compared with the rate tables in the store (printed; empty without reactions or tables)"""
    tables = rates.stored_tables(store)
    if not database.reactions or not tables:
        if database.reactions:
            print(f'{len(database.reactions)} reactions: no rate tables in the store (literature template --rates)')
        return []
    results = rates.explain_reactions(database, tables)
    print(rule('/Reactions', min(shutil.get_terminal_size((200, 24)).columns, 200), heavy=True))
    print(styled(f'{len(database.reactions)} reactions compared with {len(tables)} rate tables', 'heading'))
    print('\n'.join(rates.terminal(results, pathlib.Path(str(database.path)).name)))
    print(styled(rates.summary(results), 'heading'))
    return results


def explain(args: argparse.Namespace) -> int:
    """Where the cross-sections of an existing database come from (numbers compared with everything in the store)"""
    from piclas_db import explain as explaining  # noqa: PLC0415

    store = Store(args.store)
    try:
        old = read_database(args.source)
    except DatabaseReadError as e:
        print(f'ERROR: {e}')
        return 1
    sections = set(getattr(args, 'section', None) or ['cross-sections', 'species', 'reactions'])
    results: list = []
    if 'cross-sections' in sections or args.report or args.recipe_out:
        pool = explaining.candidates(store)
        results = explaining.explain_database(old, pool)
    if 'cross-sections' in sections:
        print(styled(f'{args.source}: {sum(len(p.cross_sections) for p in old.collision_pairs.values())} cross-sections compared with {len(pool)} candidates in {store.root}', 'heading'))
        print('\n'.join(explaining.terminal(results)))
        print()
        print(styled(explaining.summary(results), 'heading'))
        print()
    if 'species' in sections:
        explain_species(old, store)
    reactions = explain_reactions(old, store) if 'reactions' in sections else []
    if args.report:
        text = explaining.report(args.source, results)
        if 'species' in sections:
            text += species_report(old, store)
        if reactions:
            text += '\n## Reactions\n\n```\n' + '\n'.join(line for result in reactions for line in rates.describe(result)) + '\n```\n\n' + rates.summary(reactions) + '\n'
        pathlib.Path(args.report).write_text(text, encoding='utf-8')
        print(f'Report: {args.report}')
    if args.recipe_out:
        pathlib.Path(args.recipe_out).write_text(explaining.recipe_draft(args.source, results), encoding='utf-8')
        print(f'Recipe draft: {args.recipe_out}')
    return 0


def add_species_parameters(derivation: Derivation, old: Database, store: Store) -> list[str]:
    """species_parameters of the derived recipe: the species values that the species tables in the store give (rebuild --explain:
    ✓ or ≈); returns the values several tables give (recipe notes)"""
    from piclas_db import species_tables  # noqa: PLC0415
    from piclas_db.recipe import SpeciesParameterSelection  # noqa: PLC0415

    selections, alternatives = species_tables.recipe_selections(old.species, species_tables.stored_species_tables(store))
    derivation.recipe.species_parameters = [SpeciesParameterSelection(Requirement.parse(source), attributes, species) for source, attributes, species in selections]
    return alternatives


def run(args: argparse.Namespace) -> int:
    """Rebuild an existing database from the original files and compare the result with the original"""
    if args.explain:
        return explain(args)
    if getattr(args, 'section', None):
        print('ERROR: --section only with --explain')
        return 1
    if not args.output:
        print('ERROR: give the rebuilt file with -o (or use --explain)')
        return 1
    output = pathlib.Path(args.output)
    recipe_file = pathlib.Path(args.recipe_out) if args.recipe_out else output.with_suffix('.recipe.yaml')
    if output.exists() and not args.force:
        print(f'ERROR: {output} exists (use --force to overwrite)')
        return 1
    store = Store(args.store)
    try:
        old = read_database(args.source)
        embedded = provenance.read(old.attributes)
        if embedded.recipe_intact and not args.derive:
            # Built by piclas-db: the embedded recipe (with the exact original files) is used instead of deriving one
            assert embedded.recipe is not None
            recipe_text = embedded.recipe
            derivation = Derivation(recipe=parse_recipe(recipe_text, f'embedded in {args.source}'))
            origin = f'Recipe embedded in {args.source} (piclas-db {embedded.version}, {embedded.created})'
        else:
            derivation = derive(old, store, levels_from_nist=args.levels_from_nist)
            if old.reactions:
                specs, models, notes = rates.specs_from_database(old, rates.stored_tables(store))
                derivation.recipe.reaction_specs, derivation.recipe.chemistry_models = specs, models
                derivation.unresolved.extend(notes)
            alternatives = add_species_parameters(derivation, old, store)
            recipe_text = yaml.safe_dump(recipe_yaml(derivation.recipe, derivation.unresolved, tuple(alternatives)), sort_keys=False, allow_unicode=True, width=1000)
            origin = f'Recipe derived from {args.source}'
        recipe_file.write_text(recipe_text)
        from piclas_db.resolve import REVIEW  # noqa: PLC0415

        REVIEW.clear()  # the computed files of this rebuild only
        resolutions = resolve(store, derivation.recipe.requirements, update=not args.offline)
    except (DatabaseReadError, GitError, OSError, RecipeError) as e:
        print(f'ERROR: {e}')
        return 1

    width = min(shutil.get_terminal_size((160, 24)).columns, 200)
    print(rule(f'rebuild {args.source} -> {output}', width, heavy=True))
    print(styled(f'{origin}: {recipe_file}', 'quiet'))
    print(original_files(resolutions))
    from piclas_db.resolve import review_lines  # noqa: PLC0415

    review = review_lines(store)  # BOLSIG+ results computed for this rebuild: to look at and commit
    if review:
        print('\n'.join(review))
    missing = [resolution.requirement for resolution in resolutions if resolution.origin is Origin.MANUAL]
    if missing:
        print('\nOriginal files missing. Download them, import them and run rebuild again:\n')
        for requirement in missing:
            print('\n'.join(guide(requirement)))
            print()
        print(f'piclas-db import --source-dir ~/Downloads && piclas-db rebuild {args.source} -o {output}')
        return 1
    if not derivation.recipe.requirements and not derivation.recipe.reaction_specs:
        print('Nothing in the file can be rebuilt from original files (no usable provenance):')
        for line in derivation.unresolved:
            print(f'  {line}')
        return 1

    try:
        new, report = build(derivation.recipe, resolutions, allow_unreviewed=args.allow_unreviewed, store=store)
    except BuildError as e:
        print(f'ERROR: {e}')
        return 1
    built = rebuild_report.keys(new)  # before the copy from the old file: from the store or derived
    regrouped: list[str] = []
    copied = copy_not_rebuilt(old, new, regrouped)
    sources = [(str(resolution.requirement), resolution.entry.relative, str(resolution.entry.meta.get('sha256')), resolution.entry.meta.get('retrieved')) for resolution in resolutions if resolution.entry is not None]
    record = provenance.create(f'rebuild {args.source}', recipe_text=recipe_text, sources=sources, input_file=(pathlib.Path(args.source), old.schema.name))
    try:
        write_database(new, output, record)
    except ValueError as e:
        print(f'ERROR: {output} not written: {e}')
        return 1
    items = rebuild_report.classify(new, built, derivation.recipe)
    print('\n'.join(['', rule('Where the data come from', width, heavy=True), *rebuild_report.overview(items, width)]))
    print('\n'.join(rebuild_report.details(items, width)))

    notes = [('identified', line, 'check') for line in derivation.unresolved if 'identified by threshold' in line]
    notes += [
        ('dissociation', line, 'quiet' if 'no Ediss_eV in the file' in line else 'check' if 'choose one' in line or 'weakest bond' in line else 'ok')
        for line in derivation.unresolved
        if 'channels (ATcT 0 K)' in line or ('channels: ' in line and 'reproduced by' in line)
    ]
    notes += [('regrouped', f'{line} (not copied)', 'check') for line in regrouped]
    notes += [('note', line, 'quiet') for line in report.notes]
    notes += [('diffusion', line, 'check') for line in derivation.unresolved if line.startswith('/Diffusion-Coefficients/')]  # copied: the guide
    print('\n'.join(rebuild_report.notes_section(notes, width)))

    comparison = compare(old, read_database(output))
    print('\n'.join(['', rule('Comparison with the old file', width, heavy=True), *differences_table(comparison.differences, width, items, old)]))
    counts = Counter(difference.change.value for difference in comparison.differences)
    print(f'\nRebuilt {len(report.added)} entries from original files, copied {len(copied)} from the old file: {output}')
    print(f'Comparison with the old file: {comparison.identical} identical' + ''.join(f', {count} {change}' for change, count in sorted(counts.items())))
    return 0

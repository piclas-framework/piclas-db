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
from typing import Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import yaml

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db import provenance, rates
from piclas_db.build import BuildError, build
from piclas_db.compare import compare
from piclas_db.git import GitError
from piclas_db.guide import guide
from piclas_db.model import CollisionPair, CrossSection, Database
from piclas_db.readers import DatabaseReadError, read_database
from piclas_db.rebuild import Derivation, derive, lxcat_header, recipe_yaml, without_type
from piclas_db.recipe import RecipeError, parse_recipe
from piclas_db.resolve import Origin, Requirement, resolve
from piclas_db.common.style import rule, styled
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
                target_pair.cross_sections.append(copy.deepcopy(xsec))
                copied.append(f'/Cross-Sections/{name}/' + (f'{xsec.group}/' if xsec.group else '') + xsec.key)
    missing_reactions = [name for name in old.reactions if name not in new.reactions]
    for name in missing_reactions:
        new.reactions[name] = copy.deepcopy(old.reactions[name])
    new.surface.update(copy.deepcopy(old.surface))
    new.diffusion = copy.deepcopy(old.diffusion)
    for key, value in old.attributes.items():
        new.attributes.setdefault(key, copy.deepcopy(value))
    if missing_reactions:
        copied.append(f'{len(missing_reactions)} reaction(s)')
    if old.diffusion or old.surface:
        copied.append('diffusion and surface data')
    return copied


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
        resolutions = resolve(store, derivation.recipe.requirements, update=not args.offline)
    except (DatabaseReadError, GitError, OSError, RecipeError) as e:
        print(f'ERROR: {e}')
        return 1

    print(f'{origin}: {recipe_file}')
    for resolution in resolutions:
        print(f'  {resolution.origin.value:20s} {resolution.requirement}' + (f': {resolution.entry.relative}' if resolution.entry else ''))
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
    regrouped: list[str] = []
    copied = copy_not_rebuilt(old, new, regrouped)
    sources = [(str(resolution.requirement), resolution.entry.relative, str(resolution.entry.meta.get('sha256')), resolution.entry.meta.get('retrieved')) for resolution in resolutions if resolution.entry is not None]
    record = provenance.create(f'rebuild {args.source}', recipe_text=recipe_text, sources=sources, input_file=(pathlib.Path(args.source), old.schema.name))
    try:
        write_database(new, output, record)
    except ValueError as e:
        print(f'ERROR: {output} not written: {e}')
        return 1
    print(f'\nRebuilt {len(report.added)} entries from original files, copied {len(copied)} from the old file: {output}')
    for line in copied:
        print(f'  copied (not rebuilt)  {line}')
    for line in derivation.unresolved:
        if 'identified by threshold' in line:
            print(styled(f'  identified  {line}', 'check'))
    for line in regrouped:
        print(styled(f'  regrouped (not copied)  {line}', 'check'))
    for line in report.notes:
        print(f'  note  {line}')

    comparison = compare(old, read_database(output))
    for difference in comparison.differences:
        source = ' [different source]' if difference.different_source else ''
        print(f'  {difference.change.value:22s} {difference.path}: {difference.message}{source}')
    counts = Counter(difference.change.value for difference in comparison.differences)
    print(f'Comparison with the old file: {comparison.identical} identical' + ''.join(f', {count} {change}' for change, count in sorted(counts.items())))
    return 0

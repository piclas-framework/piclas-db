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
"""Step-by-step download instructions ('piclas-db guide'), taken from guides.yaml"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import datetime
import itertools
from dataclasses import dataclass
import importlib.resources
import re
import string
import sys
from collections.abc import Callable, Sequence
from functools import cache

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
from typing import Any, Optional

import yaml

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.resolve import Requirement
# ==================================================================================================================================

ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X']


@cache
def guides() -> dict[str, dict]:
    text = importlib.resources.files('piclas_db').joinpath('guides.yaml').read_text(encoding='utf-8')
    return yaml.safe_load(text)


def spectrum(species: str) -> str:
    """NIST spectrum name of a PICLas species: 'Ar' -> 'Ar I', 'ArIon1' -> 'Ar II'"""
    match = re.fullmatch(r'([A-Z][a-z]?)(?:Ion(\d+))?', species, re.IGNORECASE)
    if not match:
        return species
    charge = int(match.group(2) or 0)
    element = match.group(1).capitalize()
    return f'{element} {ROMAN[charge]}' if charge < len(ROMAN) else species


MOLECULES = {'co2': 'CO2', 'co': 'CO', 'n2': 'N2', 'o2': 'O2', 'h2': 'H2', 'no': 'NO', 'ch4': 'CH4', 'h2o': 'H2O', 'n2o': 'N2O', 'no2': 'NO2', 'sf6': 'SF6', 'cf4': 'CF4'}


def formula(name: str) -> str:
    """A species as LXCat lists it, from the lower-case name of a dataset: 'co2' -> 'CO2', 'h2' -> 'H2', 'ar' -> 'Ar'"""
    return MOLECULES.get(name.lower(), name.capitalize())


# LXCat databases whose name is the start of another one's: the guide names the one meant and the other (LXCat's descriptions)
SIMILAR = {
    'biagi': ('Biagi (transcription of data from SF Biagi\'s Fortran code, Magboltz)', 'Biagi-v7.1 (Magboltz version 7.1)', 'biagi-v7.1'),
    'biagi-v7.1': ('Biagi-v7.1 (Magboltz version 7.1)', 'Biagi (transcription of data from SF Biagi\'s Fortran code, Magboltz)', 'biagi'),
}


def similar(requirement: Requirement) -> list[str]:
    """Notes for databases that are easy to confuse in LXCat's list: 'lxcat/biagi/ar' selects "Biagi", not "Biagi-v7.1" (and the other way round)"""
    if requirement.provider != 'lxcat':
        return []
    databases, _, species = requirement.dataset.partition('/')
    notes = []
    for name in databases.split('+'):
        if name.lower() in SIMILAR:
            meant, other, other_name = SIMILAR[name.lower()]
            notes.append(f'  Note: LXCat lists two Biagi databases. Select exactly "{meant}", not "{other}" (that one: lxcat/{databases.replace(name, other_name)}/{species}).')
    return notes


def bolsig_file(dataset: str) -> str:
    """'biagi-v7.1/ar' -> 'bolsig-biagi-v7.1-ar-<today>.txt'"""
    databases, _, species = dataset.partition('/')
    return f'bolsig-{databases.replace("+", "-")}-{species}-{datetime.date.today().isoformat()}.txt'


def bolsig_settings(dataset: str) -> str:
    """The settings of the old file for a BOLSIG+ run (presets of the guide), or what to choose without one"""
    provider = guides()['bolsig']
    preset = (provider.get('presets') or {}).get(dataset.lower())
    common = provider.get('preset_common', '')
    return f'{preset}, {common}' if preset else f'no set of SpeciesDatabase.h5 uses {dataset}: choose Tgas and the E/N range you need ({common})'


def bolsig_sets(store: Optional[Any]) -> list[tuple[str, str, str, bool]]:
    """Electron cross-section sets as (dataset for bolsig, database, target, cross-sections in the store): those of the store, one
    per database of an LXCat download ('biagi-v7.1+phelps/ar' -> biagi-v7.1/ar, phelps/ar), then the suggestions of the guide that
    are not in the store (common LXCat sets, to download first); the presets of the guide first"""
    found: dict[str, tuple[str, str, str, bool]] = {}
    try:
        from piclas_db.store import Store  # noqa: PLC0415

        entries = (store or Store(None)).entries()
    except Exception:  # noqa: BLE001  (no store yet)
        entries = []
    for entry in entries:
        if entry.meta.get('provider') != 'lxcat' or entry.meta.get('kind') != 'cross-sections':
            continue
        databases, _, target = str(entry.meta.get('dataset', '')).partition('/')
        names = {str(item.get('name', '')).split(' ')[0].lower(): str(item.get('name', '')).split(' ')[0] for item in entry.meta.get('databases') or []}
        for database in databases.split('+'):
            if target and '^' not in target:
                found[f'{database}/{target}'] = (f'{database}/{target}', names.get(database, database), formula(target), True)
    provider = guides()['bolsig']
    for dataset in provider.get('suggestions') or []:
        database, _, target = str(dataset).partition('/')
        found.setdefault(str(dataset), (str(dataset), database[0].upper() + database[1:], formula(target), False))
    presets = [name for name in (provider.get('presets') or {}) if name in found]
    stored = sorted(name for name in found if name not in presets and found[name][3])
    suggested = sorted(name for name in found if name not in presets and not found[name][3])
    return [found[name] for name in [*presets, *stored, *suggested]]


def bolsig_install(ask: Callable[[str], str], folders: Optional[list[Any]] = None) -> Optional[Any]:
    """Install BOLSIG+ from its Linux ZIP: found in ~/Downloads, ~/Desktop or the current directory, or after the user downloaded it
    (piclas-db waits); None: not now"""
    from piclas_db.common.style import styled  # noqa: PLC0415
    from piclas_db.sources import bolsig  # noqa: PLC0415

    folders = folders or bolsig.zip_folders()
    archive = bolsig.find_zip(folders)
    if archive is None:
        print(styled('BOLSIG+ is not installed. Download it yourself (BOLSIG+ may not be redistributed):', 'heading'))
        print(f'  1. open {bolsig.URL}, page "Download", and save the Linux version (bolsigplus<date>-linux.zip) into one of: {", ".join(str(folder) for folder in folders)}')
        print('  2. press Enter here: piclas-db installs the program bolsigminus from the ZIP and runs it for the sets you select')
        while archive is None:
            if ask('Downloaded? [Enter: look again, q: without BOLSIG+] ').strip().lower() in ('q', 'n', 'no', 'quit'):
                return None
            archive = bolsig.find_zip(folders)
            if archive is None:
                print(f'  no {bolsig.ZIP_PATTERN} in {", ".join(str(folder) for folder in folders)} yet')
    try:
        program = bolsig.install(archive)
    except bolsig.BolsigError as e:
        print(styled(f'BOLSIG+ not installed: {e}', 'error'))
        return None
    print(styled(f'BOLSIG+ {bolsig.version()} installed from {archive.name}: {program}', 'ok'))
    return program


def bolsig_menu(ask: Callable[[str], str], read: Callable[[], str], store: Optional[Any]) -> None:
    """The cross-section sets to run BOLSIG+ on: a selection list (the old file's sets without a result preselected; sets whose
    cross-sections are not in the store: the download first); sets with a result in the store are skipped (said so); the others are
    run (BOLSIG+ installed) or get the guide"""
    from piclas_db.common.style import command_line, styled  # noqa: PLC0415
    from piclas_db.sources import bolsig  # noqa: PLC0415

    program = bolsig.installed() or bolsig_install(ask)
    sets = bolsig_sets(store)
    results = in_store(store, 'bolsig')
    presets = guides()['bolsig'].get('presets') or {}
    items: list[tuple[str, tuple[str, ...], bool]] = [
        (
            dataset,
            (database, target, str(presets.get(dataset, '')), 'in the store' if available else 'to download', 'in the store' if dataset in results else ''),
            dataset in presets and dataset not in results and available,
        )
        for dataset, database, target, available in sets
    ]
    print(
        styled(
            f'Select the cross-section sets to run BOLSIG+ on ({sum(item[3] for item in sets)} in the store, {sum(not item[3] for item in sets)} more to download; the sets of SpeciesDatabase.h5 without a result are selected):',
            'heading',
        )
    )
    print(styled('  cross-sections: "in the store" = the LXCat download is in the store; "to download" = not yet (piclas-db guide lxcat/<database>/<target>).', 'quiet'))
    print(styled('  BOLSIG+ result: "in the store" = BOLSIG+ was run for this set before; its result (bolsig/<database>/<target>) is in the store,', 'quiet'))
    print(styled('  rebuild uses it, and it is not run again (empty: no result yet).', 'quiet'))
    chosen = select_many(items, read, ask=ask, question='database/target', header=('database', 'target', 'settings of SpeciesDatabase.h5', 'cross-sections', 'BOLSIG+ result'))
    if not chosen:
        print('Nothing selected.')
        return
    print()
    available = {dataset for dataset, _, _, present in sets if present}
    done = [dataset for dataset in chosen if dataset in results]
    missing = [dataset for dataset in chosen if dataset not in available and dataset not in results]
    to_run = [dataset for dataset in chosen if dataset not in done and dataset not in missing]
    for dataset in done:
        print(styled(f'  skipped: bolsig/{dataset}: a result is already in the store (not run again)', 'quiet'))
    for dataset in missing:
        print(styled(f'  skipped: bolsig/{dataset}: its cross-sections are not in the store; download them first:', 'check'))
        print(command_line(f'piclas-db guide lxcat/{dataset}', 'what to select in LXCat; then piclas-db import --source-dir <folder>', indent=4))
    if not to_run:
        return
    requirements = [f'bolsig/{dataset}' for dataset in to_run]
    if program is not None:
        print(command_line('piclas-db fetch --need ' + ' '.join(requirements), 'runs BOLSIG+ on the stored cross-sections, adds the results (not committed)', indent=0))
        if ask(f'Run BOLSIG+ now for {len(to_run)} set(s)? [Y/n] ').strip().lower() in ('', 'y', 'yes', 'j', 'ja'):
            from piclas_db.piclas_db import main  # noqa: PLC0415

            main(['fetch', '--need', *requirements])
        return
    print('\n'.join(guide(Requirement(provider='bolsig', dataset=to_run[0]))))
    if len(to_run) > 1:
        print(styled('The same for the other sets:', 'heading'))
        for dataset in to_run[1:]:
            print(f'  {styled(dataset, "value")}: {bolsig_settings(dataset)}')


def placeholders(requirement: Requirement) -> dict[str, str]:
    if requirement.provider == 'bolsig':  # a BOLSIG+ run on an LXCat cross-section set: the same databases/target
        values = placeholders(Requirement(provider='lxcat', dataset=requirement.dataset))
        return values | {'file': bolsig_file(requirement.dataset), 'lxcat': requirement.dataset, 'settings': bolsig_settings(requirement.dataset)}
    if requirement.provider == 'lxcat':
        databases, _, species = requirement.dataset.partition('/')
        names = [name[0].upper() + name[1:] for name in databases.split('+')]  # 'biagi-v7.1' -> 'Biagi-v7.1'
        return {
            'databases': ', '.join(names),
            'projectile': f'e and {formula(species)}+' if 'phelps' in databases.split('+') and species.lower() in ('ar', 'he', 'xe') else 'e',  # Phelps: also the ion data (Ar+ / Ar)
            'file': f'lxcat-{databases.replace("+", "-")}-e-{species.replace("+", "-")}-{datetime.date.today().isoformat()}.txt',
            'species': ', '.join(formula(part) for part in species.split('+')),
        }
    if requirement.provider == 'nist-asd':
        species = requirement.dataset.rsplit('/', 1)[-1]
        name = re.sub(r'ion(\d+)$', r'Ion\1', species.capitalize())
        return {'spectrum': spectrum(name), 'spectrum_file': spectrum(name).replace(' ', '_') + '_levels', 'species': name}
    return {'dataset': requirement.dataset}


def guide(requirement: Requirement) -> list[str]:
    """Lines of the instructions for one original file; the parts that differ per dataset (database, species, spectrum, links) are
    highlighted (colors: common/style.py)"""
    from piclas_db.common.style import styled  # noqa: PLC0415

    provider = guides().get(requirement.provider, guides()['custom'])
    values = placeholders(requirement)
    lines = [styled(str(requirement), 'heading') + styled(f' ({title(provider)})', 'quiet')]
    lines += capabilities(provider)
    for number, step in enumerate(provider['steps'], start=1):
        first, *more = (' '.join(part.split()) for part in str(step).split('\n') if part.strip())  # \n in a step: sub-items a), b), ...
        lines.append(f'  {number}. {fill(first, values, lambda value: styled(value, "value"))}')
        lines += [f'     {fill(part, values, lambda value: styled(value, "value"))}' for part in more]
        if number == 3:  # the step that selects the databases
            lines += [styled(note, 'check') for note in similar(requirement)]
    lines.append(styled(f'  Terms: {" ".join(provider["terms"].split())}', 'quiet'))
    return lines


def title(provider: dict) -> str:
    """'LXCat (https://nl.lxcat.net): electron and ion scattering cross-sections ...'"""
    url = f' ({provider["url"]})' if provider.get('url') else ''
    return f'{provider["name"]}{url}: {provider.get("description", "")}'.rstrip(': ')


def capabilities(provider: dict) -> list[str]:
    """What piclas-db reads of a provider (✓) and what it does not read yet (–)"""
    from piclas_db.common.style import styled  # noqa: PLC0415

    lines = [f'  {styled("✓", "ok")} {item}' for item in provider.get('imports', [])]
    lines += [styled(f'  – not yet: {item}', 'quiet') for item in provider.get('not_yet', [])]
    return lines


def overview() -> list[str]:
    """All guided providers with what can be imported and what is not implemented yet"""
    from piclas_db.common.style import styled  # noqa: PLC0415

    lines = [styled('Guided sources (piclas-db guide <provider>/<dataset>, or piclas-db guide alone in a terminal: a menu)', 'heading')]
    for key, provider in guides().items():
        example = (provider.get('dataset') or {}).get('example', 'NAME')
        lines += ['', styled(f'{key:<11}', 'heading') + f' {title(provider)}' + styled(f'   e.g. piclas-db guide {key}/{example}', 'command')]
        if provider.get('automatic'):
            lines.append(f'  {styled("✓", "ok")} automatic download: piclas-db fetch --need {key}/{provider["automatic"]["dataset"].format(item="<name>")} (the menu offers a selection list)')
        lines += capabilities(provider)
    return lines


def read_key() -> str:
    """One key from the terminal without Enter: 'up', 'down', 'enter', 'quit' or the character"""
    import termios  # noqa: PLC0415
    import tty  # noqa: PLC0415

    descriptor = sys.stdin.fileno()
    saved = termios.tcgetattr(descriptor)
    try:
        tty.setcbreak(descriptor)
        key = sys.stdin.read(1)
        if key == '\x1b':
            key += sys.stdin.read(2)
    finally:
        termios.tcsetattr(descriptor, termios.TCSADRAIN, saved)
    return {'\x1b[A': 'up', '\x1b[B': 'down', '\n': 'enter', '\r': 'enter', 'q': 'quit', 'k': 'up', 'j': 'down'}.get(key, key)


def choose(options: Sequence[tuple[str, ...]], read: Callable[[], str] = read_key, out: Any = None, header: Optional[tuple[str, ...]] = None, quiet_column: Optional[tuple[int, str]] = None) -> Optional[str]:
    """A selection list in the terminal: arrows (or j/k) move, Enter selects, q quits; options are (key, column, ...): the columns
    are shown aligned (with a header line), the key is returned (or None)"""
    from piclas_db.common.style import styled  # noqa: PLC0415

    out = out or sys.stdout
    index = 0
    rows = [*([header] if header else []), *(option[1:] for option in options)]
    widths = [max(len(row[column]) for row in rows) for column in range(len(rows[0]))]

    def columns(row: tuple[str, ...], selected: bool = False) -> str:
        cells = [f'{cell:<{width}}' for cell, width in zip(row, widths, strict=True)]
        if quiet_column and not selected and row[quiet_column[0] - 1] == quiet_column[1]:  # e.g. 'by hand' in gray
            cells[quiet_column[0] - 1] = styled(cells[quiet_column[0] - 1], 'quiet')
        return '   '.join(cells).rstrip()

    def draw(first: bool) -> None:
        if not first:
            out.write(f'\x1b[{len(options)}A')  # back to the first option
        for number, option in enumerate(options):
            selected = number == index
            line = f'{"❯" if selected else " "} {columns(option[1:], selected)}'
            out.write('\r\x1b[K' + (styled(line, 'command') if selected else line) + '\n')
        out.flush()

    if header:
        out.write(styled(f'  {columns(header)}', 'quiet') + '\n')
    draw(True)
    while True:
        key = read()
        if key == 'up':
            index = (index - 1) % len(options)
        elif key == 'down':
            index = (index + 1) % len(options)
        elif key == 'enter':
            return options[index][0]
        elif key in ('quit', '\x1b', '\x03'):
            return None
        draw(False)


def menu(ask: Callable[[str], str] = input, read: Callable[[], str] = read_key, store: Optional[Any] = None) -> Optional[Requirement]:
    """piclas-db guide without arguments in a terminal: choose the provider, see what it offers, give the dataset"""
    from piclas_db.common.style import command_line, styled  # noqa: PLC0415

    providers = guides()
    print(styled('Which source? (arrows or j/k, Enter, q to quit)', 'heading'))
    rows = [
        (str(name), str(provider['name']), str(provider.get('url') or '–'), 'automatic' if provider.get('automatic') else 'semi-automatic' if provider.get('menu') else 'by hand', str(provider.get('description', '')))
        for name, provider in providers.items()
    ]
    key = choose(rows, read, header=('name', 'url', 'download', 'description'), quiet_column=(3, 'by hand'))
    if key is None:
        return None
    provider = providers[key]
    print('\n'.join([styled(title(provider), 'heading'), *capabilities(provider)]))
    if provider.get('automatic'):
        return automatic(key, provider, ask, read, store)
    if provider.get('menu') and key == 'bolsig':
        bolsig_menu(ask, read, store)
        return None
    print(command_line(f'piclas-db guide {key}/<dataset>', 'next time: this guide directly', indent=0))
    dataset = provider.get('dataset') or {}
    answer = ask(f'{dataset.get("ask", "dataset")} [{dataset.get("example", "")}]: ').strip() or str(dataset.get('example', ''))
    print()
    return Requirement.parse(f'{key}/{answer}')


@dataclass
class Choice:
    """An entry of a check list: its name (returned) and the cells shown"""

    name: str
    cells: tuple[str, ...]
    chosen: bool


def select_many(
    items: list[tuple[str, tuple[str, ...], bool]],
    read: Callable[[], str] = read_key,
    out: Any = None,
    ask: Callable[[str], str] = input,
    question: str = 'names',
    header: Optional[tuple[str, ...]] = None,
    describe: Optional[Callable[[str], tuple[str, ...]]] = None,
) -> Optional[list[str]]:
    """A check list in the terminal: items are (name, cells, preselected), the cells in aligned columns under the header. Arrows (or
    j/k) move, Space toggles, a: all or none, e: enter further names by hand (their cells from describe), Enter confirms, q quits.
    Returns the selected names in list order (None: quit)"""
    from piclas_db.common.style import styled  # noqa: PLC0415

    out = out or sys.stdout
    entries = list(itertools.starmap(Choice, items))
    describe = describe or (lambda name: (name, '(entered by hand)'))
    index = 0
    drawn = 0

    def draw() -> None:
        nonlocal drawn
        if drawn:
            out.write(f'\x1b[{drawn}A')
        rows = [*([header] if header else []), *(entry.cells for entry in entries)]
        widths = [max(len(row[column]) if column < len(row) else 0 for row in rows) for column in range(max(len(row) for row in rows))] if rows else []

        def columns(cells: tuple[str, ...]) -> str:
            return '   '.join(f'{cell:<{width}}' for cell, width in zip(cells, widths, strict=False)).rstrip()

        lines = 0
        if header:
            out.write('\r\x1b[K' + styled(f'      {columns(header)}', 'quiet') + '\n')
            lines += 1
        for number, entry in enumerate(entries):
            line = f'{"❯" if number == index else " "} [{"x" if entry.chosen else " "}] {columns(entry.cells)}'
            out.write('\r\x1b[K' + (styled(line, 'command') if number == index else (line if entry.chosen else styled(line, 'quiet'))) + '\n')
        out.write('\r\x1b[K' + styled(f'  {sum(entry.chosen for entry in entries)} selected: ' + ' '.join(entry.name for entry in entries if entry.chosen), 'value') + '\n')
        out.flush()
        drawn = lines + len(entries) + 1

    out.write(styled('  arrows or j/k: move, Space: select, a: all/none, e: enter by hand, Enter: done, q: quit', 'quiet') + '\n')
    draw()
    while True:
        key = read()
        if key == 'up' and entries:
            index = (index - 1) % len(entries)
        elif key == 'down' and entries:
            index = (index + 1) % len(entries)
        elif key == ' ' and entries:
            entries[index].chosen = not entries[index].chosen
        elif key == 'a':
            everything = not all(entry.chosen for entry in entries)
            for entry in entries:
                entry.chosen = everything
        elif key == 'e':
            typed = ask(f'  {question}: ')
            drawn += 1  # the question line
            known = {entry.name: entry for entry in entries}
            for name in re.split(r'[\s,]+', typed.strip()):
                name = name if '*' in name else name.lower()  # noqa: PLW2901  (ATcT IDs as typed, species names in lower case)
                if name and name not in known:
                    known[name] = Choice(name, describe(name), True)
                    entries.append(known[name])
                elif name:
                    known[name].chosen = True
        elif key == 'enter':
            return [entry.name for entry in entries if entry.chosen]
        elif key in ('quit', '\x1b', '\x03'):
            return None
        draw()


SUPERSCRIPTS = str.maketrans(string.digits + '+-', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻')
SUBSCRIPTS = str.maketrans(string.digits, '₀₁₂₃₄₅₆₇₈₉')


def symbol(species: str) -> str:
    """Chemical symbol of a PICLas species: 'ArIon1' -> 'Ar⁺', 'CIon2' -> 'C²⁺', 'N2Ion1' -> 'N₂⁺', 'electron' -> 'e⁻'"""
    if species.lower() == 'electron':
        return 'e⁻'
    match = re.fullmatch(r'(.+?)(?:Ion(\d+))?', species)
    if not match:
        return species
    body = re.sub(r'(?<=[A-Za-z])(\d+)', lambda digits: digits.group(1).translate(SUBSCRIPTS), match.group(1))
    charge = int(match.group(2) or 0)
    return body + (f'{charge if charge > 1 else ""}+'.translate(SUPERSCRIPTS) if charge else '')


def automatic(key: str, provider: dict, ask: Callable[[str], str], read: Callable[[], str], store: Optional[Any]) -> Optional[Requirement]:
    """A source piclas-db downloads itself: a selection list of datasets (the defaults; those already in the store unselected), then
    the one-line command, run now if wanted. Returns None (nothing left to guide)"""
    from piclas_db.common.style import command_line, styled  # noqa: PLC0415
    from piclas_db.sources.identify import atct_dataset  # noqa: PLC0415

    settings = provider['automatic']
    stored = in_store(store, key)
    defaults = settings.get('defaults') or {}
    values = dict(defaults) if isinstance(defaults, dict) else {name: name for name in defaults}  # name -> value (NIST: the same)

    def dataset(value: str) -> str:
        return atct_dataset(value) if key == 'atct' else str(settings['dataset']).format(item=value)  # ATcT: '630-08-0*0' -> '630-08-0-0'

    def describe(name: str) -> tuple[str, ...]:
        value = values.get(name, name)
        status = 'in the store' if dataset(value) in stored else ''
        if key == 'nist-asd':
            species = re.sub(r'ion(\d+)$', r'Ion\1', name.capitalize())
            return (symbol(species), name, spectrum(species), status)
        if key == 'atct':
            species = re.sub(r'ion(\d+)$', r'Ion\1', MOLECULES.get(name, name.capitalize()))
            return (symbol(species) if name in values else '', name if name in values else '', value, status)
        return (name, status)

    header = {'nist-asd': ('symbol', 'piclas', 'NIST', 'store'), 'atct': ('symbol', 'piclas', 'ATcT ID', 'store')}.get(key, (key, 'store'))
    for line in str(settings.get('empty', '')).strip().splitlines():
        print(styled(f'  {line}', 'quiet'))
    items = [(name, describe(name), dataset(value) not in stored) for name, value in values.items()]
    print(styled(f'Select what to download ({len(items)} in the default list, the ones not in the store are selected):', 'heading'))
    chosen = select_many(items, read, ask=ask, question=str(settings.get('ask', 'names')), header=header, describe=describe)
    if not chosen:
        print('Nothing selected.')
        return None
    requirements = [f'{key}/{dataset(values.get(name, name))}' for name in chosen]
    print()
    print(command_line('piclas-db fetch --need ' + ' '.join(requirements), 'downloads them into the store (also for scripts and the CI of the private store)', indent=0))
    if ask('Download now? [Y/n] ').strip().lower() in ('', 'y', 'yes', 'j', 'ja'):
        from piclas_db.piclas_db import main  # noqa: PLC0415

        main(['fetch', '--need', *requirements])
        print(command_line('piclas-db push', 'the new files into the private repository', indent=0))
    return None


def in_store(store: Optional[Any], provider: str) -> set[str]:
    """Datasets of a provider that are in the store (empty without a store)"""
    try:
        from piclas_db.store import Store  # noqa: PLC0415

        entries = (store or Store(None)).entries()
    except Exception:  # noqa: BLE001  (no store yet: nothing is in it)
        return set()
    return {str(entry.meta.get('dataset')) for entry in entries if entry.meta.get('provider') == provider}


def fill(text: str, values: dict[str, str], mark: Callable[[str], str] = lambda value: value) -> str:
    """Replace the {placeholders} that have a value (passed through mark, e.g. to highlight them), keep the others"""
    return re.sub(r'\{(\w+)\}', lambda match: mark(values[match.group(1)]) if match.group(1) in values else match.group(0), text)

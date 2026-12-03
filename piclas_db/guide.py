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
import importlib.resources
import re
import sys
from collections.abc import Callable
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


def placeholders(requirement: Requirement) -> dict[str, str]:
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


def choose(options: list[tuple[str, ...]], read: Callable[[], str] = read_key, out: Any = None, header: Optional[tuple[str, ...]] = None) -> Optional[str]:
    """A selection list in the terminal: arrows (or j/k) move, Enter selects, q quits; options are (key, column, ...): the columns
    are shown aligned (with a header line), the key is returned (or None)"""
    from piclas_db.common.style import styled  # noqa: PLC0415

    out = out or sys.stdout
    index = 0
    rows = [*([header] if header else []), *(option[1:] for option in options)]
    widths = [max(len(row[column]) for row in rows) for column in range(len(rows[0]))]

    def columns(row: tuple[str, ...]) -> str:
        return '   '.join(f'{cell:<{width}}' for cell, width in zip(row, widths, strict=True)).rstrip()

    def draw(first: bool) -> None:
        if not first:
            out.write(f'\x1b[{len(options)}A')  # back to the first option
        for number, option in enumerate(options):
            line = f'{"❯" if number == index else " "} {columns(option[1:])}'
            out.write('\r\x1b[K' + (styled(line, 'command') if number == index else line) + '\n')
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


def menu(ask: Callable[[str], str] = input, read: Callable[[], str] = read_key) -> Optional[Requirement]:
    """piclas-db guide without arguments in a terminal: choose the provider, see what it offers, give the dataset"""
    from piclas_db.common.style import styled  # noqa: PLC0415

    providers = guides()
    print(styled('Which source? (arrows or j/k, Enter, q to quit)', 'heading'))
    key = choose([(name, provider['name'], provider.get('url') or '–', provider.get('description', '')) for name, provider in providers.items()], read, header=('name', 'url', 'description'))
    if key is None:
        return None
    provider = providers[key]
    print('\n'.join([styled(title(provider), 'heading'), *capabilities(provider)]))
    print(styled(f'(next time directly: piclas-db guide {key}/<dataset>)', 'quiet'))
    dataset = provider.get('dataset') or {}
    answer = ask(f'{dataset.get("ask", "dataset")} [{dataset.get("example", "")}]: ').strip() or str(dataset.get('example', ''))
    print()
    return Requirement.parse(f'{key}/{answer}')


def fill(text: str, values: dict[str, str], mark: Callable[[str], str] = lambda value: value) -> str:
    """Replace the {placeholders} that have a value (passed through mark, e.g. to highlight them), keep the others"""
    return re.sub(r'\{(\w+)\}', lambda match: mark(values[match.group(1)]) if match.group(1) in values else match.group(0), text)

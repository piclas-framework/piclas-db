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
"""Derivation of a recipe from an existing database ('piclas-db rebuild')

The provenance stored in an old file is used to find out which original data it was made of:

* cross-sections with an LXCat reference ('Biagi-v7.1 database, www.lxcat.net, ...') and an LXCat header in 'Info'
  (SPECIES: e / Ar) -> LXCat database and species; ion-neutral pairs without header (e.g. Ar-ArIon1) -> 'Ar^+ / Ar'
* cross-sections with an LXCat header but without database name: identified by species, process and update time in the LXCat
  downloads of the store (the update time is unique per LXCat process)
* cross-sections whose header names no process of the store (LXCat changed the text or the update time since): the one process of
  the same species with the same state and threshold, or, if there is none, with the same threshold; noted in the recipe
* electronic levels of atoms and atomic ions (and of species with a NIST reference, or all with --levels-from-nist) -> NIST ASD

* reactions -> the rate table row (literature extraction) with the same C, n and T_d, preferably from the paper of one of the
  reaction's chemistry models; reactions in no table keep their values as 'arrhenius' with 'source unknown'

Everything else cannot be rebuilt automatically and is listed. Species attributes, diffusion and surface data are not derived from
original files yet; rebuild copies them from the old file.
"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import ast
import operator
import re
from dataclasses import dataclass, field
from typing import Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.build import excitation_evidence, threshold
from piclas_db.model import CrossSection, Database
from piclas_db.recipe import CrossSectionSelection, LevelSelection, Recipe
from piclas_db.resolve import Requirement
from piclas_db.sources.atct import ATcTSpecies
from piclas_db.sources.identify import database_slug, slug
from piclas_db.sources.lxcat import LXCatProcess, canonical_process, load_lxcat
from piclas_db.store import Store, StoreEntry
# ==================================================================================================================================


@dataclass
class Derivation:
    recipe: Recipe
    unresolved: list[str] = field(default_factory=list)  # entries of the old file that cannot be rebuilt


def lxcat_database(xsec: CrossSection, pair_reference: Optional[str]) -> Optional[str]:
    """LXCat database name from a recommended reference, e.g. 'Biagi-v7.1' from 'Biagi-v7.1 database, www.lxcat.net, ...'"""
    match = re.match(r'\s*(.+?)\s+database,\s*www\.lxcat\.net', xsec.provenance.reference or pair_reference or '', re.IGNORECASE)
    return match.group(1) if match else None


def lxcat_species(xsec: CrossSection, pair: str) -> Optional[str]:
    """LXCat SPECIES from the stored header, otherwise from the pair name of ion-neutral data (Ar-ArIon1 -> 'Ar^+ / Ar')"""
    text = xsec.provenance.info
    if text:
        try:
            header = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            header = {}
        if isinstance(header, dict) and header.get('SPECIES'):
            return str(header['SPECIES'])
    match = re.fullmatch(r'(\w+?)-(\w+?)Ion1', pair) or re.fullmatch(r'(\w+?)Ion1-(\w+?)', pair)
    if match and match.group(1) == match.group(2):
        return f'{match.group(1)}^+ / {match.group(1)}'
    first, _, second = pair.partition('-')
    if 'electron' in (first, second):
        return f'e / {second if first == "electron" else first}'
    return None


def find_lxcat(store: Store, database: str, species: str) -> Optional[StoreEntry]:
    """Newest LXCat file in the store that contains the database and species"""
    target = species.rsplit('/', maxsplit=1)[-1].strip()
    matches = [
        entry
        for entry in store.entries()
        if entry.meta.get('provider') == 'lxcat'
        and any(str(item.get('name', '')).lower().startswith(database.lower()) for item in entry.meta.get('databases') or [])
        and any(key.replace(' ', '').startswith(species.replace(' ', '') + ':') for key in (entry.meta.get('processes') or {}))
        and target in (entry.meta.get('species') or [])
    ]
    return max(matches, key=lambda entry: str(entry.meta.get('retrieved') or ''), default=None)


def lxcat_header(xsec: CrossSection) -> dict[str, str]:
    """LXCat header stored in 'Info' (SPECIES, PROCESS, PARAM., COMMENT, UPDATED), empty if there is none"""
    if not xsec.provenance.info:
        return {}
    try:
        header = ast.literal_eval(xsec.provenance.info)
    except (ValueError, SyntaxError):
        return {}
    return {str(key): str(value) for key, value in header.items()} if isinstance(header, dict) else {}


def fingerprint(species: str, process: str, updated: str) -> tuple[str, str, str]:
    """Species, process (canonical: TXT and XML spelling alike) and update time of an LXCat process"""
    return species.replace(' ', ''), canonical_process(process).replace(' ', ''), updated.strip()


Match = tuple[str, StoreEntry, str, LXCatProcess]  # database, download, the process as written there, the process


def lxcat_index(store: Store) -> dict[tuple[str, str, str], Match]:
    """Every LXCat process in the store by species, process and update time (unique per process in LXCat) -> database, file, the
    process as written in the file"""
    index: dict[tuple[str, str, str], Match] = {}
    for entry in store.entries():
        if entry.meta.get('provider') != 'lxcat' or entry.meta.get('kind') != 'cross-sections':
            continue
        try:
            parsed = load_lxcat(entry.path)
        except (OSError, ValueError):
            continue
        for process in parsed.processes:
            if process.updated:
                index[fingerprint(process.species, process.process, process.updated)] = (process.database, entry, process.process, process)
    return index


def header_threshold(header: dict[str, str]) -> Optional[float]:
    found = re.search(r'E\s*=\s*([0-9.eE+-]+)\s*eV', header.get('PARAM.', ''))
    return float(found.group(1)) if found else None


def without_type(process: str) -> str:
    """'E + N2 -> E + N2(W3), Vibrational Excitation' -> 'E+N2->E+N2(W3)' (the type after the last comma varies between versions)"""
    return canonical_process(process).rsplit(',', 1)[0].replace(' ', '')


def identify_changed(index: dict[tuple[str, str, str], Match], header: dict[str, str], database: Optional[str]) -> Optional[Match]:
    """The process of the store that an old header names whose text or update time LXCat has changed since: same species and
    threshold, of the given database; with the same state if several; None unless exactly one"""
    value = header_threshold(header)
    if value is None or not header.get('SPECIES') or not header.get('PROCESS'):
        return None
    species = header['SPECIES'].replace(' ', '')
    candidates = {(match[0], match[2]): match for key, match in index.items() if key[0] == species and threshold(match[3]) == value and (database is None or match[0].lower().startswith(database.lower()))}
    if len(candidates) > 1:
        candidates = {key: match for key, match in candidates.items() if without_type(match[2]) == without_type(header['PROCESS'])}
    return next(iter(candidates.values())) if len(candidates) == 1 else None


def derive(database: Database, store: Store, levels_from_nist: bool = False) -> Derivation:
    # NumOfAtoms, InteractionID, PreviousState, ... from the formula; ChargeIC from the name; every species of the old file named, so
    # that the derivations reach species no source creates (the electron)
    derivation = Derivation(recipe=Recipe(path=f'derived from {database.path}', structure='formula', charges='name'))
    derivation.recipe.species = {name: {} for name in sorted(database.species)}
    selections: dict[tuple[str, str], CrossSectionSelection] = {}
    index = lxcat_index(store)
    used: dict[tuple[str, str], list[str]] = {}  # selection -> processes of the old file found in the store (as written there)
    unidentified: set[tuple[str, str]] = set()  # selections with a cross-section of the old file without LXCat header match
    hints: dict[tuple[str, str], dict[str, tuple[str, LXCatProcess]]] = {}  # selection -> process -> (group in the old file, the process)

    for pair in database.collision_pairs.values():
        # Database of each LXCat species in this pair, for cross-sections without reference (e.g. ionization written by
        # create_xsec_db_lxcat.py without 'Reference')
        known: dict[str, str] = {}
        for xsec in pair.cross_sections:
            lxcat, species = lxcat_database(xsec, pair.provenance.reference), lxcat_species(xsec, pair.name)
            if lxcat and species:
                known.setdefault(species.replace(' ', ''), lxcat)
        for xsec in pair.cross_sections:
            name = f'{pair.name}/' + (f'{xsec.group}/' if xsec.group else '') + xsec.key
            species = lxcat_species(xsec, pair.name)
            lxcat = lxcat_database(xsec, pair.provenance.reference) or (known.get(species.replace(' ', '')) if species and xsec.provenance.info else None)
            header = lxcat_header(xsec)
            match = index.get(fingerprint(header.get('SPECIES', ''), header.get('PROCESS', ''), header.get('UPDATED', ''))) if header.get('UPDATED') else None
            if match is None and header and xsec.group in ('VIBRATION', 'ELECTRONIC', 'ROTATION'):
                match = identify_changed(index, header, lxcat)
                if match is not None:
                    derivation.unresolved.append(
                        f'/Cross-Sections/{name}: identified by threshold as {match[2]!r} ({match[3].updated or "no update time"}); the old header says {header["PROCESS"]!r} ({header.get("UPDATED") or "no update time"})'
                    )
            if lxcat is None and match is not None:
                # Identified by the LXCat header (species, process and update time) in a download in the store
                lxcat = re.split(r'\s+database|\s*\(', match[0], maxsplit=1)[0].strip()
                species = header['SPECIES']
            if not lxcat or not species:
                reason = 'no LXCat reference' if not lxcat else 'LXCat species unknown'
                derivation.unresolved.append(f'/Cross-Sections/{name}: {reason} ({xsec.provenance.reference or "no reference"})')
                continue
            key = (lxcat.lower(), species.replace(' ', ''))
            if match is not None:
                used.setdefault(key, []).append(match[2])
                if xsec.group in ('VIBRATION', 'ELECTRONIC', 'ROTATION'):
                    hints.setdefault(key, {})[match[2]] = (xsec.group, match[3])
            else:
                unidentified.add(key)
            if key not in selections:
                entry = find_lxcat(store, lxcat, species)
                target = species.rsplit('/', maxsplit=1)[-1].strip()
                source = (
                    Requirement(provider='lxcat', dataset=str(entry.meta['dataset']), sha256=str(entry.meta['sha256'])[:8]) if entry else Requirement(provider='lxcat', dataset=f'{database_slug(lxcat)}/{slug(target)}')
                )
                selections[key] = CrossSectionSelection(source=source, species=species, database=lxcat, pair=pair.name)

    for key, selection in selections.items():  # only the processes the old file has (else the rebuild adds all others of the download)
        if key not in unidentified and used.get(key):
            selection.processes = sorted(set(used[key]))
        for process_text, (group, process) in hints.get(key, {}).items():  # the LXCat text does not say the kind: the old file's
            if not excitation_evidence(process)[1]:
                selection.kinds[process_text] = group
                derivation.unresolved.append(f'{selection.species} {process_text}: kind not in the LXCat text, {group} as in the old file')
    derivation.recipe.cross_sections = list(selections.values())

    for species_entry in database.species.values():
        if species_entry.electronic_levels is None:
            continue
        reference = species_entry.provenance.reference or ''
        kind = atomic_kind(species_entry.name)
        path = f'/Species/{species_entry.name}/ElectronicLevel'
        if kind == 'bare nucleus':  # no electrons: no spectrum in NIST ASD; PICLas needs one level, g = 1 at E = 0
            derivation.unresolved.append(f'{path}: bare nucleus, no levels in NIST ASD (one level g = 1, E = 0: copied)')
        elif kind == 'atom' or levels_from_nist or 'nist' in reference.lower():  # atoms and atomic ions: always NIST ASD
            derivation.recipe.levels.append(LevelSelection(source=Requirement('nist-asd', f'levels/{slug(species_entry.name)}'), species=species_entry.name))
        else:
            derivation.unresolved.append(f'{path}: molecule, not in NIST ASD (molecular constants, e.g. Huber and Herzberg 1979: not implemented yet)')
    add_atct_species(derivation, database, store)
    add_diffusion_sets(derivation, database, store)
    return derivation


def add_diffusion_sets(derivation: Derivation, database: Database, store: Store) -> None:
    """/Diffusion-Coefficients from BOLSIG+: a set of the old file (<target>-electron/<database>) is rebuilt from a BOLSIG+ result
    in the store, or by running BOLSIG+ if it is installed (piclas-db guide); otherwise it is copied (the rebuild names the guide)"""
    from piclas_db.recipe import DiffusionSelection  # noqa: PLC0415
    from piclas_db.sources import bolsig  # noqa: PLC0415
    from piclas_db.sources.identify import database_slug  # noqa: PLC0415

    results = {str(entry.meta.get('dataset')) for entry in store.entries() if entry.meta.get('provider') == 'bolsig'}
    runnable = bolsig.installed() is not None
    for diffusion in database.diffusion:
        target = diffusion.pair.removesuffix('-electron')
        dataset = f'{database_slug(diffusion.database)}/{target.lower()}'
        if dataset in results or runnable:
            names = [name for name in diffusion.datasets if name in bolsig.QUANTITIES]
            derivation.recipe.diffusion.append(DiffusionSelection(source=Requirement('bolsig', dataset), pair=diffusion.pair, database=diffusion.database, datasets=names))
        else:
            derivation.unresolved.append(f'/Diffusion-Coefficients/{diffusion.pair}/{diffusion.database}: no BOLSIG+ result in the store and BOLSIG+ not installed: piclas-db guide bolsig/{dataset}')


def add_atct_species(derivation: Derivation, database: Database, store: Store) -> None:
    """'atct: <ID>' for every species with an ATcT record in the store that matches it (formula, charge, heat of formation within
    the tolerance of atct map); HeatOfFormation_K and MassIC then come from the record. Only records in the store are used (atct map
    --get or fetch --need atct/... stores them); the others are listed"""
    from piclas_db.atct_map import Status, map_species  # noqa: PLC0415
    from piclas_db.sources.atct import ATcTError, parse_atct  # noqa: PLC0415

    records = []
    for entry in store.entries():
        if entry.meta.get('provider') == 'atct':
            try:
                records += parse_atct(entry.path.read_text(encoding='utf-8'))
            except (OSError, ATcTError):
                derivation.unresolved.append(f'ATcT record {entry.relative} cannot be read')
    if not records:
        return
    names = [name for name in sorted(database.species) if name != 'electron']
    chosen: dict[str, ATcTSpecies] = {}
    for mapping in map_species(database, names, lambda _: records):
        if mapping.chosen is not None:
            derivation.recipe.species.setdefault(mapping.species, {})['atct'] = mapping.chosen.record.atct_id
            chosen[mapping.species] = mapping.chosen.record
        elif mapping.status is Status.CHECK:
            closest = ', '.join(f'{candidate.record.atct_id} ({candidate.deviation:+.2f} kJ/mol)' if candidate.deviation is not None else candidate.record.atct_id for candidate in mapping.candidates[:3])
            derivation.unresolved.append(f'/Species/{mapping.species}: ATcT records in the store, none clearly the file\'s ({closest}): add atct: <ID> to the recipe')
        else:
            derivation.unresolved.append(f'/Species/{mapping.species}: no ATcT record in the store ({mapping.status.value})')
    add_dissociation_channels(derivation, database, chosen)


EDISS_TOLERANCE = 0.01  # eV: a channel reproduces the file's Ediss_eV (rounded to two decimals, or from an older ATcT version)


def channels(name: str, records: dict[str, ATcTSpecies]) -> list[tuple[str, str, float]]:
    """Dissociation of a molecule into two species of the database with ATcT records: (fragment, fragment, D0 in eV) from the
    enthalpies of formation at 0 K, D0 = dfH0(A) + dfH0(B) - dfH0(AB); charge and composition conserved"""
    from piclas_db.atct_map import piclas_name  # noqa: PLC0415
    from piclas_db.derive import dissociation_energy  # noqa: PLC0415

    parsed = piclas_name(name)
    if parsed is None:
        return []
    _, counts, charge = parsed
    found = []
    names = sorted(records)
    for i, first in enumerate(names):
        for second in names[i:]:
            a, b = piclas_name(first), piclas_name(second)
            if a is None or b is None or a[2] + b[2] != charge:
                continue
            combined = {element: a[1].get(element, 0) + b[1].get(element, 0) for element in set(a[1]) | set(b[1])}
            if combined != counts:
                continue
            energy = dissociation_energy(records[name], [records[first], records[second]])
            if energy is not None:
                found.append((first, second, energy))
    return sorted(found, key=operator.itemgetter(2))


def add_dissociation_channels(derivation: Derivation, database: Database, records: dict[str, ATcTSpecies]) -> None:
    """'dissociation: A + B' for polyatomic molecules: the one channel whose D0 (ATcT, 0 K) reproduces the file's Ediss_eV;
    otherwise the weakest bond (lowest D0); every choice is listed with all channels (another bond: dissociation in the recipe)"""
    from piclas_db.atct_map import piclas_name  # noqa: PLC0415

    for name in sorted(records):
        parsed = piclas_name(name)
        if parsed is None or sum(parsed[1].values()) < 3:
            continue
        found = channels(name, records)
        stored = database.species[name].attributes.get('Ediss_eV')
        value = float(stored) if isinstance(stored, (int, float)) else None
        listed = ', '.join(f'{first} + {second} {energy:.4f} eV' for first, second, energy in found) or 'none'
        matching = [item for item in found if value is not None and abs(item[2] - value) <= EDISS_TOLERANCE]
        if len(matching) == 1:
            first, second, energy = matching[0]
            derivation.recipe.species[name]['dissociation'] = f'{first} + {second}'
            derivation.unresolved.append(f'/Species/{name}: Ediss_eV {value:g} eV reproduced by {first} + {second} ({energy:.4f} eV, ATcT 0 K); channels: {listed}')
        elif value is not None and found:
            # the file's value is reproduced by no channel (or several): the weakest bond, the lowest D0 (the energy at which the
            # molecule can first dissociate); PICLas uses Ediss_eV of polyatomic molecules as an upper bound of the temperature
            # search and for QK dissociation of the molecule, so another bond is a choice in the recipe
            first, second, energy = found[0]
            derivation.recipe.species[name]['dissociation'] = f'{first} + {second}'
            reason = f'Ediss_eV {value:g} eV of the file reproduced by {"no" if not matching else "several"} channel(s)'
            derivation.unresolved.append(f'/Species/{name}: {reason}; the weakest bond taken: {first} + {second} ({energy:.4f} eV); channels (ATcT 0 K): {listed}; another one with dissociation: <A> + <B> in the recipe')
        else:
            reason = 'no Ediss_eV in the file' if value is None else 'no channel into species of the file with ATcT records'
            derivation.unresolved.append(f'/Species/{name}: {reason}; channels (ATcT 0 K): {listed}: choose one with dissociation: <A> + <B> in the recipe')


ELEMENTS = [
    'H',
    'He',
    'Li',
    'Be',
    'B',
    'C',
    'N',
    'O',
    'F',
    'Ne',
    'Na',
    'Mg',
    'Al',
    'Si',
    'P',
    'S',
    'Cl',
    'Ar',
    'K',
    'Ca',
    'Sc',
    'Ti',
    'V',
    'Cr',
    'Mn',
    'Fe',
    'Co',
    'Ni',
    'Cu',
    'Zn',
    'Ga',
    'Ge',
    'As',
    'Se',
    'Br',
    'Kr',
    'Rb',
    'Sr',
    'Y',
    'Zr',
    'Nb',
    'Mo',
    'Tc',
    'Ru',
    'Rh',
    'Pd',
    'Ag',
    'Cd',
    'In',
    'Sn',
    'Sb',
    'Te',
    'I',
    'Xe',
    'Cs',
    'Ba',
    'La',
    'Ce',
    'Pr',
    'Nd',
    'Pm',
    'Sm',
    'Eu',
    'Gd',
    'Tb',
    'Dy',
    'Ho',
    'Er',
    'Tm',
    'Yb',
    'Lu',
    'Hf',
    'Ta',
    'W',
    'Re',
    'Os',
    'Ir',
    'Pt',
    'Au',
    'Hg',
    'Tl',
    'Pb',
    'Bi',
]  # atomic number = position + 1


def atomic_kind(species: str) -> str:
    """'atom' (also atomic ions: Ar, ArIon1, CIon5), 'bare nucleus' (no electrons left: HIon1, HeIon2, CIon6) or 'molecule'"""
    match = re.fullmatch(r'([A-Z][a-z]?)(?:Ion(\d+))?', species)
    if not match or match.group(1) not in ELEMENTS:
        return 'molecule'
    return 'bare nucleus' if int(match.group(2) or 0) >= ELEMENTS.index(match.group(1)) + 1 else 'atom'


def recipe_yaml(recipe: Recipe, unresolved: list[str], alternatives: tuple[str, ...] = ()) -> dict[str, object]:
    data: dict[str, object] = {'description': recipe.path}
    if recipe.cross_sections:
        data['cross_sections'] = [
            {'source': str(selection.source), 'database': selection.database, 'species': selection.species, 'pair': selection.pair}
            | ({'processes': selection.processes} if selection.processes else {})
            | ({'kinds': dict(selection.kinds)} if selection.kinds else {})
            for selection in recipe.cross_sections
        ]
    if recipe.levels:
        data['levels'] = [{'source': str(selection.source), 'species': selection.species} | ({} if selection.estimated else {'estimated': False}) for selection in recipe.levels]
    if recipe.masses != 'record':
        data['masses'] = recipe.masses
    if recipe.charges != 'data':
        data['charges'] = recipe.charges
    if recipe.structure != 'data':
        data['structure'] = recipe.structure
    if recipe.species:
        data['species'] = {name: dict(attributes) or None for name, attributes in recipe.species.items()}
    if recipe.diffusion:
        data['diffusion'] = [{'source': str(selection.source), 'pair': selection.pair, 'database': selection.database} | ({'datasets': selection.datasets} if selection.datasets else {}) for selection in recipe.diffusion]
    if recipe.species_parameters:
        data['species_parameters'] = [{'source': str(selection.source), 'attributes': selection.attributes, 'species': selection.species} for selection in recipe.species_parameters]
    if recipe.chemistry_models:
        data['chemistry_models'] = dict(recipe.chemistry_models)
    if recipe.reaction_specs:
        from piclas_db.rates import spec_yaml  # noqa: PLC0415

        data['reactions'] = {name: spec_yaml(spec) for name, spec in recipe.reaction_specs.items()}
    notes = []
    if unresolved:
        notes += ['No usable provenance in the old file (rebuilt only if the selected original data contain them):', *unresolved]
    if alternatives:
        notes += ['Species values that several stored tables give (the first is used; choose another by moving its species_parameters entry):', *alternatives]
    if notes:
        data['notes'] = notes
    return data

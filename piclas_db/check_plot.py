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
"""The picture of a dry run (literature add -n): what was extracted, drawn the way it will be used, next to the record as
<name>.check.pdf, so that a misread value (a spike), a wrong unit (the whole curve off by a power of ten) or a difference to a
database is seen at a glance. Series: sigma(E) in PICLas units, with the database's dataset of the same assignment. Rate tables:
k(T_x) per reaction (one page each), every third-body row a curve, the database's reaction dashed, and below the ratio database/paper
(where a small difference in T_d, invisible in k, shows as a curve away from 1)."""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import pathlib
from typing import Any, Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import numpy as np

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.model import Database
# ==================================================================================================================================

TEMPERATURES = np.geomspace(1000.0, 30000.0, 200)  # K: the range of entry flows


def pdf_path(record_path: pathlib.Path) -> pathlib.Path:
    return record_path.parent / record_path.name.replace('.extraction.yaml', '.check.pdf')


def labelled(values: np.ndarray, extra: int = 3) -> list[int]:
    """Indices of the points to label: first (the first above zero), maximum, last and a few in between (evenly spread over the
    index), each once"""
    n = len(values)
    if not n:
        return []
    positive = np.flatnonzero(values > 0)
    first = int(positive[0]) if len(positive) else 0
    must = [first, int(np.argmax(values)), n - 1]
    chosen = list(must)
    for index in (round(n * (i + 1) / (extra + 1)) for i in range(extra)):
        if all(abs(index - other) > max(3, n // 20) for other in chosen):  # not next to a point already labelled
            chosen.append(min(max(index, 0), n - 1))
    return sorted(set(chosen))


def short(value: float) -> str:
    return f'{value:.4g}'


def series_pdf(record_path: pathlib.Path, record: dict, data: np.ndarray, database: Optional[Database] = None, printed: Optional[tuple[np.ndarray, np.ndarray]] = None) -> tuple[pathlib.Path, Optional[str]]:
    """sigma(E) of a series (eV, m^2) as a PDF; with a database its dataset of the same pair, kind and key, dashed. Returns the file
    and the name of the database dataset drawn (None if none)"""
    from piclas_db.plot import plt  # noqa: PLC0415  (Agg backend: files only)

    assignment = (record.get('quantity') or {}).get('assignment') or {}
    figure, axis = plt.subplots(figsize=(7, 4.5))
    axis.loglog(data[:, 0], data[:, 1], 'o-', markersize=3, zorder=2, label=f'{record["source"]["paper"]}/{record["name"]} ({len(data)} points)')
    shown = None
    if database is not None and assignment.get('pair') in database.collision_pairs:
        for xsec in database.collision_pairs[assignment['pair']].cross_sections:
            if xsec.kind.name == assignment.get('kind') and (xsec.key == assignment.get('key') or not assignment.get('key')):
                shown = f'{assignment["pair"]}/{xsec.kind.name}/{xsec.key}'
                # wide and pale underneath, so that the extraction stays visible where both agree
                axis.loglog(xsec.data[:, 0], xsec.data[:, 1], '-', color='tab:orange', linewidth=4, alpha=0.45, zorder=1, label=f'{pathlib.Path(str(database.path)).name}: {shown}')
                break
    if printed is not None:  # labels with the values as printed, in the paper's units, to find them on the page
        energy, sigma = printed
        columns = record.get('columns') or {}
        units = (str((columns.get('energy') or {}).get('unit') or ''), str((columns.get('cross_section') or {}).get('unit') or ''))
        positive = data[data[:, 1] > 0, 1]
        middle = float(np.sqrt(positive.min() * positive.max())) if len(positive) else 0.0  # the middle of the log axis
        placed: list[tuple[float, bool]] = []  # (energy, high) of the labels so far
        for index in labelled(sigma):
            role = 'first' if index == labelled(sigma)[0] else 'last' if index == len(sigma) - 1 else 'max' if index == int(np.argmax(sigma)) else 'row'
            right = index > len(sigma) / 2  # labels point inwards, away from the axes
            high = data[index, 1] > middle
            near = sum(1 for x, side in placed if side == high and abs(np.log10(data[index, 0] / x)) < 1.3)  # labels close by: stacked
            placed.append((data[index, 0], high))
            axis.annotate(
                f'{role} {index + 1}: {short(energy[index])} {units[0]}\n{short(sigma[index])} {units[1]}',
                (data[index, 0], data[index, 1]),
                xytext=(-10 if right else 10, (-30 - 28 * near) if high else (14 + 28 * near)),
                textcoords='offset points',
                ha='right' if right else 'left',
                fontsize=7,
                arrowprops={'arrowstyle': '-', 'color': '0.5', 'linewidth': 0.6},
                bbox={'boxstyle': 'round,pad=0.2', 'facecolor': 'white', 'edgecolor': '0.7', 'alpha': 0.85},
            )
            axis.plot(data[index, 0], data[index, 1], 'o', markersize=5, markerfacecolor='none', markeredgecolor='black', zorder=3)
    positive = data[data[:, 1] > 0, 1]
    if len(positive):  # a steep onset (fit formulas) would stretch the axis over many decades: six below the maximum are enough
        axis.set_ylim(bottom=max(float(positive.min()), float(positive.max()) * 1e-6) / 2, top=float(positive.max()) * 3)
    axis.set_xlabel('collision energy (eV)')
    axis.set_ylabel('cross section (m$^2$)')
    title = ' / '.join(str(assignment[key]) for key in ('pair', 'kind', 'key') if assignment.get(key)) or 'no assignment yet'
    axis.set_title(f'{title}\n{(record.get("quantity") or {}).get("description") or ""}'[:120], fontsize=9)
    axis.grid(True, which='both', alpha=0.3)
    axis.legend(fontsize=8)
    figure.tight_layout()
    path = pdf_path(record_path)
    figure.savefig(path)
    plt.close(figure)
    return path, shown


def rates_pdf(record_path: pathlib.Path, record: dict, rows: list, unit: str, database: Optional[Database] = None, model: Optional[str] = None) -> pathlib.Path:
    """k(T_x) of a rate table in PICLas units, one page per reaction (all its third-body rows); with a database the reaction the
    comparison found for each row, dashed (other values in red)"""
    from matplotlib.backends.backend_pdf import PdfPages  # noqa: PLC0415

    from piclas_db import rates  # noqa: PLC0415
    from piclas_db.plot import plt  # noqa: PLC0415

    reactions: dict[str, list] = {}
    for row in rows:
        reactions.setdefault(str(row.key), []).append(row)
    path = pdf_path(record_path)
    with PdfPages(path) as pdf:
        for block in reactions.values():
            figure, (axis, ratio) = plt.subplots(2, 1, figsize=(7, 6), sharex=True, gridspec_kw={'height_ratios': [3, 1.3]})
            compared = False
            for index, row in enumerate(block):
                color = f'C{index % 10}'
                k = row.prefactor(unit) * TEMPERATURES**row.n * np.exp(-row.Td / TEMPERATURES)
                bodies = ', '.join(row.third_bodies) or '-'
                axis.loglog(TEMPERATURES, k, '-', color=color, linewidth=2, label=f'row {row.row} [{bodies}]')
                if database is None:
                    continue
                found, closest = rates.database_matches(database, row, unit, model)
                name = found[0] if found else closest[0] if closest else None
                if name:
                    attributes = database.reactions[name].attributes
                    C, n, Td = (rates.as_float(attributes.get(item)) for item in ('Arrhenius-Prefactor', 'Arrhenius-Powerfactor', 'Activation-Energy_K'))
                    k_db = C * TEMPERATURES**n * np.exp(-Td / TEMPERATURES)
                    axis.loglog(TEMPERATURES, k_db, '--', color='red' if not found else color, linewidth=1, label=f'{"=" if found else "≠"} {name}')
                    quotient = k_db / k
                    ratio.semilogx(TEMPERATURES, quotient, '-', color=color, label=f'row {row.row}')
                    if not found:  # the ratio at both ends, to read the size of the difference
                        for end, align in ((0, 'left'), (-1, 'right')):
                            ratio.annotate(f'{quotient[end]:.3g}', (TEMPERATURES[end], quotient[end]), xytext=(0, 4), textcoords='offset points', ha=align, fontsize=7, color=color)
                    compared = True
            axis.set_ylabel('k (m$^3$/s; m$^6$/s, three bodies)')
            axis.set_title(f'{record["source"]["paper"]}/{record["name"]}: {block[0].reaction}', fontsize=9)
            axis.grid(True, which='both', alpha=0.3)
            axis.legend(fontsize=7, ncol=2)
            ratio.axhline(1.0, color='0.5', linewidth=0.8)
            ratio.set_ylabel('database / paper', fontsize=8)
            if not compared:
                ratio.text(0.5, 0.5, 'not compared (no database, or no such reaction in it)', transform=ratio.transAxes, ha='center', va='center', fontsize=8, color='0.4')
            ratio.set_xlabel('controlling temperature T$_x$ (K)')
            ratio.grid(True, which='both', alpha=0.3)
            figure.tight_layout()
            pdf.savefig(figure)
            plt.close(figure)
    return path


KIND_COLORS = {'EFFECTIVE': 'black', 'ELASTIC': 'black', 'BACKSCATTER': 'tab:gray', 'ROTATION': 'tab:purple', 'VIBRATION': 'tab:green', 'ELECTRONIC': 'tab:blue', 'REACTION': 'tab:red'}
THIN_KINDS = ('ROTATION', 'VIBRATION', 'ELECTRONIC')  # many curves each: thin lines


MARKERS = ('o', 'x', '*', '+', 's', '^', 'v', 'D', 'P', '<', '>', 'h', '1', 'X', 'p', '2')  # within a kind, as LXCat draws them
LINES = ('--', ':')


KIND_ORDER = ('EFFECTIVE', 'ELASTIC', 'BACKSCATTER', 'ROTATION', 'VIBRATION', 'ELECTRONIC', 'REACTION')


def drawing_order(xsec: Any) -> tuple[int, float, str]:
    """Overview and pages: by kind (elastic first, ionization last), within a kind by threshold"""
    kind = xsec.kind.name
    try:
        threshold = float(xsec.key)
    except ValueError:
        threshold = xsec.threshold if xsec.threshold is not None else float('inf')
    return (KIND_ORDER.index(kind) if kind in KIND_ORDER else len(KIND_ORDER), threshold, xsec.key)


def process_label(number: int, xsec: Any) -> str:
    """Legend entry of a process in the overview: its number, kind and key (threshold or products)"""
    kind = xsec.kind.name
    key = '' if xsec.key in (kind, xsec.group) else f' {xsec.key}'
    return f'{number} {kind.lower()}{key}'[:44]


def process_style(kind: str, index: int, points: int) -> dict[str, Any]:
    """Line, symbol and color of the index-th process of a kind, the same on the overview and on the process's own page"""
    return {
        'linestyle': LINES[index % 2],
        'marker': MARKERS[index % len(MARKERS)],
        'markevery': max(1, points // 25),  # long tables: about 25 symbols per curve
        'markersize': 4 if kind in THIN_KINDS else 5,
        'color': KIND_COLORS.get(kind, 'tab:orange'),
        'linewidth': 0.9,
    }


def styles(cross_sections: list) -> list[dict[str, Any]]:
    """process_style of every cross-section (in drawing order)"""
    seen: dict[str, int] = {}
    result = []
    for xsec in cross_sections:
        kind = xsec.kind.name
        result.append(process_style(kind, seen.get(kind, 0), len(xsec.data)))
        seen[kind] = seen.get(kind, 0) + 1
    return result


def overview(pdf: Any, pair_name: str, cross_sections: list, others: dict, database: Optional[Database]) -> None:
    """All cross-sections of a pair on one page, as LXCat draws them: numbered, each with its own symbol and line style; one color
    per kind; the database's dataset of the same key wide and pale underneath in the same color"""
    from piclas_db.compare import matching_key  # noqa: PLC0415
    from piclas_db.plot import plt  # noqa: PLC0415

    figure, axis = plt.subplots(figsize=(11, 6))
    counts: dict[str, list[int]] = {}  # kind -> [in the download, with a database dataset]
    values: list[float] = []
    for number, (xsec, style) in enumerate(zip(cross_sections, styles(cross_sections), strict=True), start=1):
        kind = xsec.kind.name
        count = counts.setdefault(kind, [0, 0])
        count[0] += 1
        data = xsec.data[xsec.data[:, 1] > 0] if len(xsec.data) else xsec.data
        other = others.get(matching_key(xsec))
        if other is not None and len(other.data):
            count[1] += 1
            positive = other.data[other.data[:, 1] > 0]
            axis.loglog(positive[:, 0], positive[:, 1], '-', color=style['color'], linewidth=4, alpha=0.25, zorder=1)
        if len(data):
            axis.loglog(data[:, 0], data[:, 1], zorder=2, label=process_label(number, xsec), **style)
            values += [float(np.min(data[:, 1])), float(np.max(data[:, 1]))]
    if database is not None:
        axis.plot([], [], '-', color='0.6', linewidth=4, alpha=0.4, label=f'{pathlib.Path(str(database.path)).name} (wide, pale)')
    if values:
        high = max(values)
        axis.set_ylim(bottom=max(min(values), high * 1e-6) / 2, top=high * 3)
    axis.set_xlabel('energy (eV)')
    axis.set_ylabel('cross section (m$^2$)')
    kinds = ', '.join(f'{kind.lower()} {number}' + (f' ({matched} in the database)' if database is not None else '') for kind, (number, matched) in counts.items())
    axis.set_title(f'{pair_name}: all {len(cross_sections)} cross-section(s) of the download, each on its own on the next pages\n{kinds}', fontsize=9)
    axis.grid(True, which='both', alpha=0.3)
    entries = len(cross_sections) + (database is not None)
    axis.legend(fontsize=7 if entries <= 30 else 5.5, ncol=1 + entries // 26, loc='upper left', bbox_to_anchor=(1.01, 1.0), borderaxespad=0)
    figure.tight_layout()
    pdf.savefig(figure)
    plt.close(figure)


def lxcat_pdf(path: pathlib.Path, download: Database, database: Optional[Database] = None, progress: Optional[Any] = None) -> tuple[pathlib.Path, int, int]:
    """First, per collision pair, all cross-sections on one page (overview); then every cross-section of an LXCat download (as converted for PICLas: pair, kind, key) on its own page, with first, maximum and
    last point labelled; with a database its dataset of the same pair, kind and key underneath. Returns the file, the number of
    cross-sections and how many of them show a database dataset"""
    from matplotlib.backends.backend_pdf import PdfPages  # noqa: PLC0415

    from piclas_db.compare import matching_key  # noqa: PLC0415
    from piclas_db.plot import plt  # noqa: PLC0415  (Agg backend: files only)

    import time  # noqa: PLC0415

    pages = shown = 0
    started = time.monotonic()
    total = sum(len(pair.cross_sections) + 1 for pair in download.collision_pairs.values())  # pages: overview + one per process
    if progress is not None:
        progress.total = total
    with PdfPages(path) as pdf:
        for pair_name, pair in download.collision_pairs.items():
            others = {matching_key(xsec): xsec for xsec in database.collision_pairs[pair_name].cross_sections} if database is not None and pair_name in database.collision_pairs else {}
            ordered = sorted(pair.cross_sections, key=drawing_order)
            if progress is not None:
                progress.show(pages, f'{pair_name}: overview', started)
            overview(pdf, pair_name, ordered, others, database)
            pages += 1
            for number, (xsec, style) in enumerate(zip(ordered, styles(ordered), strict=True), start=1):
                if progress is not None:
                    progress.show(pages, f'{pair_name}: {number} of {len(ordered)}', started)
                data = xsec.data[xsec.data[:, 1] > 0] if len(xsec.data) else xsec.data
                figure, axis = plt.subplots(figsize=(7, 4.5))
                if len(data):
                    axis.loglog(data[:, 0], data[:, 1], zorder=2, label=f'{process_label(number, xsec)} ({len(xsec.data)} points)', **{**style, 'markevery': 1})
                other = others.get(matching_key(xsec))
                if other is not None and len(other.data):
                    shown += 1
                    positive = other.data[other.data[:, 1] > 0]
                    axis.loglog(
                        positive[:, 0],
                        positive[:, 1],
                        '-',
                        color=style['color'],
                        linewidth=4,
                        alpha=0.3,
                        zorder=1,
                        label=f'{pathlib.Path(str(database.path)).name}: {pair_name}/{other.group or other.kind.name}/{other.key}' if database else '',
                    )
                for index in labelled(data[:, 1], extra=1) if len(data) else []:
                    right = index > len(data) / 2
                    axis.annotate(
                        f'{short(data[index, 0])} eV\n{short(data[index, 1])} m²',
                        (data[index, 0], data[index, 1]),
                        xytext=(-10 if right else 10, 14),
                        textcoords='offset points',
                        ha='right' if right else 'left',
                        fontsize=7,
                        arrowprops={'arrowstyle': '-', 'color': '0.5', 'linewidth': 0.6},
                        bbox={'boxstyle': 'round,pad=0.2', 'facecolor': 'white', 'edgecolor': '0.7', 'alpha': 0.85},
                    )
                if len(data):
                    values = np.concatenate([data[:, 1], other.data[other.data[:, 1] > 0, 1]]) if other is not None else data[:, 1]  # both curves in view
                    low, high = float(np.min(values)), float(np.max(values))
                    axis.set_ylim(bottom=max(low, high * 1e-6) / 2, top=high * 3)
                axis.set_xlabel('energy (eV)')
                axis.set_ylabel('cross section (m$^2$)')
                axis.set_title(f'{number} of {len(ordered)}: {pair_name} / {xsec.group or xsec.kind.name} / {xsec.key}' + ('' if other is not None or database is None else '  (not in the database)'), fontsize=9)
                axis.grid(True, which='both', alpha=0.3)
                axis.legend(fontsize=8, loc='best')  # two entries: inside, the plot keeps its width
                figure.tight_layout()
                pdf.savefig(figure)
                plt.close(figure)
                pages += 1
    if progress is not None:
        progress.clear()
    return path, pages - len(download.collision_pairs), shown

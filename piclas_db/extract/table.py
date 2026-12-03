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
"""Tables from PDF files ('piclas-db extract --table')

Words with their positions come from the text layer of the PDF, or from OCR (Tesseract) for scanned pages. The table is found by its
caption ('TABLE 12.', 'Table 2:'), above or below it; on two-column pages only the column of the caption is used. Columns are
separated where no word of a data row lies; cells are the words of a column in a row. Numbers are read in the notations of papers:
'9.70E−07', '9.5185(-4)' (= 9.5185e-4), '0.003 51' (digit groups), footnote marks are removed. A table that continues on the next
page ('—Continued') is joined.
"""

# ----------------------------------------------------------------------------------------------------------------------------------
# Standard libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import operator
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import Any, Optional

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.extract.vector import ExtractError, require_pdfplumber
# ==================================================================================================================================

MINUS = str.maketrans({'−': '-', '–': '-', '—': '-', '\u2009': '', '\u202f': '', '\xa0': ''})
NUMBER = re.compile(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+|\([-+]?\d+\))?')


@dataclass
class Word:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float


@dataclass
class Table:
    number: str
    caption: str
    pages: list[int]
    header: list[str]  # one text per column
    rows: list[list[str]] = field(default_factory=list)
    source: str = 'text'  # 'text' or 'ocr'


def parse_number(text: str) -> Optional[float]:
    """Number in the notations of papers, None for anything else ('-', labels)"""
    cleaned = text.translate(MINUS).replace(' ', '').rstrip('*∗†‡abcd').replace('(cid:1)', '').replace('(cid:2)', '')
    if not cleaned or not NUMBER.fullmatch(cleaned):
        return None
    match = re.fullmatch(r'(.+)\(([-+]?\d+)\)', cleaned)
    if match:
        return float(match.group(1)) * 10.0 ** int(match.group(2))
    return float(cleaned)


# ----------------------------------------------------------------------------------------------------------------------------------
# Words
# ----------------------------------------------------------------------------------------------------------------------------------
def text_words(page: Any) -> list[Word]:
    chars = page.chars
    if chars and sum(c['bottom'] - c['top'] < 1.0 for c in chars) > 0.5 * len(chars):
        return baseline_words(chars)  # characters without height (Type 3 fonts, e.g. Laux 1995): grouped by their baselines
    return [Word(w['text'], w['x0'], w['x1'], w['top'], w['bottom']) for w in page.extract_words(keep_blank_chars=False, x_tolerance=1.5)]


# Glyphs of math fonts whose text layer has no Unicode map, by (part of) the font name: TeX (Boyd 2007), the fonts of AIAA's
# typesetter (Gökçen 2007), Elsevier's (Johnston 2014), Realpage (Park et al. 2001), and Type 3 fonts without name (Laux 1995)
FONT_GLYPHS: dict[str, dict[str, str]] = {
    'CMSY': {'!': '→', '(cid:0)': '−', '(cid:1)': '·', '(cid:2)': '×', '(cid:3)': '∗'},
    'CMMI': {':': '.'},
    'AdvP49C2A1': {'(cid:1)': '=', '(cid:2)': '+', '(cid:3)': '−', '(cid:4)': '⇌', '(cid:5)': '×'},
    'AdvP3E483E': {':': '.'},
    'AdvMacMthSyN': {'þ': '+', '(cid:3)': '−', 'ð': '(', 'Þ': ')'},
    'AdvEls-Ent1': {'2': '↔'},
    'RealpageACS4': {'¡': '−', '!': '→', 'C': '+', 'p': '√'},
    'RealpageLMS1': {'¡': '−'},
    'unknown': {'!': '→', '(cid:0)': '−', '(cid:1)': '·', ':': '.'},
}


def glyph(char: dict, extra: Optional[dict[str, str]] = None) -> str:
    """The character a glyph stands for: the user's map (--glyphs), then the known math fonts"""
    text = str(char['text'])
    if extra and text in extra:
        return extra[text]
    font = str(char.get('fontname') or 'unknown').split('+')[-1]
    for name, table in FONT_GLYPHS.items():
        if name in font and text in table:
            return table[text]
    return text


def char_words(page: Any, extra: Optional[dict[str, str]] = None) -> list[Word]:
    """Words built from the characters of the text layer, for tables whose words the PDF library cannot group (characters set one by
    one, exponents as small raised digits, math glyphs without Unicode): lines from the baselines of normal-size characters, smaller
    characters joined to the nearest line (raised digits after a digit become an exponent: 10 with raised 21 -> 10^21), words from
    characters closer than a third of the font size, glyphs mapped by font (FONT_GLYPHS, --glyphs)"""
    chars = [c for c in page.chars if str(c['text']).strip()]
    upright = [c for c in chars if c.get('upright', True)]
    if len(upright) > 0.5 * len(chars):
        chars = upright  # not the rotated margin text ('Downloaded by ...'); Type 3 fonts may report no character as upright
    if not chars:
        return []
    if sum(c['bottom'] - c['top'] < 1.0 for c in chars) > 0.5 * len(chars):
        return [Word(tex_cleaned(w.text), w.x0, w.x1, w.top, w.bottom) for w in baseline_words([{**c, 'text': glyph(c, extra)} for c in chars])]
    height = float(page.height)
    for char in chars:  # the baseline from the text matrix: independent of the glyph box, which differs between fonts
        matrix = char.get('matrix')
        char['bottom'] = height - float(matrix[5]) if matrix else char['bottom']
    sizes = sorted(c['size'] for c in chars)
    size = sizes[len(sizes) // 2]
    normal = [c for c in chars if c['size'] >= 0.85 * size]
    bases: list[float] = []
    for bottom in sorted(c['bottom'] for c in normal):
        if not bases or bottom - bases[-1] > 0.35 * size:
            bases.append(bottom)
    rows: dict[float, list[dict]] = {base: [] for base in bases}
    by_base: dict[float, list[dict]] = {base: [] for base in bases}
    for char in normal:
        by_base[min(bases, key=lambda b: abs(b - char['bottom']))].append(char)
    for char in chars:
        near = [b for b in bases if abs(b - char['bottom']) <= 0.7 * size]
        if char['size'] < 0.85 * size:  # a sub- or superscript belongs to the line of the character it follows (not of another column)
            adjacent = [b for b in near if any(-0.5 * size <= char['x0'] - c['x1'] <= 0.6 * size for c in by_base[b])]
            near = adjacent or near
        base = min(near or bases, key=lambda b: abs(b - char['bottom']))
        if abs(base - char['bottom']) <= 0.7 * size:
            small = char['size'] < 0.85 * size
            rows[base].append({**char, 'text': glyph(char, extra), 'raised': small and char['bottom'] < base - 0.2 * size})
    words: list[Word] = []
    for base, members in rows.items():
        current: list[dict] = []
        for char in sorted(members, key=operator.itemgetter('x0')):
            # sub- and superscripts (smaller) may be set a little apart from their base character: 3.0 ¹⁴, N ₂, NO ⁺
            limit = 0.6 * size if char['size'] < 0.85 * size and current and current[-1]['size'] >= 0.85 * size else 0.3 * size
            if current and char['x0'] - current[-1]['x1'] > limit:
                words.append(joined(current, base, size))
                current = []
            current.append(char)
        if current:
            words.append(joined(current, base, size))
    return words


def baseline_words(chars: list[dict]) -> list[Word]:
    """Words from characters whose boxes have no height: lines from the most frequent baselines; characters up to 6 pt above or below
    a line are its sub- or superscripts, raised digits after a digit become an exponent ('10' with raised '−9' -> '10^−9'); characters
    closer than 2 pt form a word. All words get the same height (the line spacing is all that is known)."""
    baselines: dict[float, int] = {}
    for char in chars:
        baselines[round(char['top'], 0)] = baselines.get(round(char['top'], 0), 0) + 1
    lines: list[float] = []  # main baselines: the most frequent first, others within 6 pt of one are its sub- or superscripts
    for base, count in sorted(baselines.items(), key=lambda item: -item[1]):
        if count >= 3 and all(abs(base - line) > 6.0 for line in lines):
            lines.append(base)
    lines.sort()
    rows: dict[float, list[dict]] = {base: [] for base in lines}
    for char in chars:
        base = min(lines, key=lambda line: abs(line - char['top']), default=None)
        if base is not None and abs(base - char['top']) <= 6.0:
            rows[base].append({**char, 'raised': base - char['top'] > 2.0})
    words: list[Word] = []
    for base, members in rows.items():
        current: list[dict] = []
        for char in sorted(members, key=operator.itemgetter('x0')):
            if current and char['x0'] - current[-1]['x1'] > 2.0:
                words.append(joined(current, base))
                current = []
            current.append(char)
        if current:
            words.append(joined(current, base))
    return words


def joined(chars: list[dict], base: float, size: float = 9.0) -> Word:
    text = ''
    for index, char in enumerate(chars):
        exponent = char['raised'] and (index == 0 or not chars[index - 1]['raised']) and re.search(r'\d$', text) and re.match(r'[\d−-]', char['text'])
        text += ('^' if exponent else '') + char['text']
    return Word(text, chars[0]['x0'], chars[-1]['x1'], base - size, base)


def ocr_words(page: Any) -> list[Word]:
    """Words of a scanned page by OCR, coordinates in pt"""
    if shutil.which('tesseract') is None:
        raise ExtractError('the page has no text layer and Tesseract is not installed for OCR')
    resolution = 400
    scale = resolution / 72
    with tempfile.NamedTemporaryFile(suffix='.png') as file:
        page.to_image(resolution=resolution).original.save(file.name)
        tsv = subprocess.run(['tesseract', file.name, '-', '--psm', '6', 'tsv'], capture_output=True, text=True, check=False).stdout
    words = []
    for line in tsv.splitlines()[1:]:
        fields = line.split('\t')
        if len(fields) == 12 and fields[11].strip() and float(fields[10]) > 0:
            left, top, width, height = (int(fields[i]) / scale for i in (6, 7, 8, 9))
            words.append(Word(fields[11].strip(), left, left + width, top, top + height))
    return words


def grouped(words: list[Word]) -> list[list[Word]]:
    """Words grouped into lines by their vertical centre"""
    lines: list[list[Word]] = []
    for word in sorted(words, key=lambda w: (w.top + w.bottom) / 2):
        centre = (word.top + word.bottom) / 2
        if lines and abs(centre - sum((w.top + w.bottom) / 2 for w in lines[-1]) / len(lines[-1])) < 0.45 * (word.bottom - word.top):
            lines[-1].append(word)
        else:
            lines.append([word])
    return lines


def lines_of(words: list[Word]) -> list[list[Word]]:
    """Words grouped into lines (by their vertical centre), each line sorted from left to right; sub- and superscripts (smaller
    words that overlap a line of normal words, e.g. the 2 of N2 set lower) join that line instead of forming a line of their own"""
    heights = sorted(w.bottom - w.top for w in words)
    typical = heights[len(heights) // 2] if heights else 0.0
    small = [w for w in words if w.bottom - w.top < 0.8 * typical]
    lines = grouped([w for w in words if w.bottom - w.top >= 0.8 * typical])
    alone = []
    for word in small:
        overlaps = [(min(word.bottom, max(w.bottom for w in line)) - max(word.top, min(w.top for w in line)), index) for index, line in enumerate(lines)]
        best = max(overlaps, default=(0.0, -1))
        if best[0] > 0.3 * (word.bottom - word.top):
            lines[best[1]].append(word)
        else:
            alone.append(word)  # small text of its own (a table in a smaller font): lines among themselves
    lines += grouped(alone)
    lines.sort(key=lambda line: sum((w.top + w.bottom) / 2 for w in line) / len(line))
    return [sorted(line, key=lambda w: w.x0) for line in lines]


def column_of_caption(words: list[Word], caption: Word, width: float) -> list[Word]:
    """On a two-column page (no word crosses the middle) only the words of the caption's column"""
    middle = width / 2
    # judged near the caption only: figures or headings elsewhere on the page may cross the middle
    near = [w for w in words if caption.top - 250 < w.top < caption.top + 250]
    crossing = sum(1 for w in near if w.x0 < middle - 2 < middle + 2 < w.x1)
    if crossing > 0.02 * len(near):
        return words
    left = caption.x0 < middle
    column = [w for w in words if (w.x1 <= middle + 2) == left]
    return column if caption in column else words  # a caption across the middle: no column layout here


# ----------------------------------------------------------------------------------------------------------------------------------
# Table
# ----------------------------------------------------------------------------------------------------------------------------------
def numeric_count(line: list[Word]) -> int:
    return sum(1 for word in line if parse_number(word.text) is not None)


ARROWS = ('→', '⇌', '↔', '⇔', '⇄', '->', '<->', '<=>', '\uf0ae', '\uf0ab')  # reaction arrows (the last two: Symbol font in some PDFs)


def reaction_row(line: list[Word]) -> bool:
    """Row of a reaction table: a reaction arrow and at least one number (rate coefficient, exponent or temperature)"""
    texts = [word.text for word in line]
    # a rate needs a decimal number or one of 2+ digits (not '1s → 2s' in a header of transitions)
    # '!' alone is the arrow of TeX's symbol font in PDFs whose text layer keeps the font positions (Laux 1995, Boyd 2007)
    arrow = any(any(arrow in text for arrow in ARROWS) for text in texts) or ('!' in texts[1:-1] and texts.index('!', 1) > 1)
    return arrow and any(re.search(r'\d\.\d|\d{2}', text) for text in texts[1:])


EMPTY_CELLS = ('—', '–', '-', '…', '...')  # placeholders of empty cells in data tables


def tabular(line: list[Word]) -> bool:
    """Data row: at least two numbers, and numbers are the majority of the words (header lines like 'n = 2' are not data); or a row of a
    reaction table (species and an arrow are words, not numbers)"""
    count = numeric_count(line)
    empty = sum(1 for word in line if word.text in EMPTY_CELLS)  # '—' where a table has no value (an ion not formed): a cell, not text
    return (count >= 2 and count + empty >= 0.5 * len(line)) or reaction_row(line)


def find_captions(words: list[Word], number: str) -> list[tuple[Word, str]]:
    """Possible captions of table <number> ('TABLE12.', 'TABLE 12.', 'Table 2:') with the text of their line; references in
    the running text ('as shown in Table 7.') are candidates too and are discarded when no table follows them"""
    pattern = re.compile(rf'^(TABLE|Table|TABELLE|Tabelle)\s*{re.escape(number)}[.:]?$')  # also German theses (Tabelle A.1)
    found = []
    for index, word in enumerate(words):
        if pattern.match(word.text) or (word.text in ('TABLE', 'Table', 'TABELLE', 'Tabelle') and index + 1 < len(words) and re.fullmatch(rf'{re.escape(number)}[.:]?', words[index + 1].text)):
            line = [w for w in words if abs((w.top + w.bottom) / 2 - (word.top + word.bottom) / 2) < 3 and w.x0 >= word.x0 - 1]
            found.append((word, ' '.join(w.text for w in sorted(line, key=lambda w: w.x0))))
    # upper-case captions ('TABLE') first: they are captions, 'Table' may also be a reference in the text
    return sorted(found, key=lambda item: item[0].text.startswith(('Table', 'Tabelle')))


def superscripts_only(line: list[Word], previous: list[Word]) -> bool:
    """A line of only small words right below a table row: its sub- or superscripts that the text layer put on a line of their own"""
    height = sorted(w.bottom - w.top for w in previous)[len(previous) // 2]
    return all(w.bottom - w.top < 0.8 * height and len(w.text) <= 3 for w in line) and min(w.top for w in line) - max(w.bottom for w in previous) < 0.6 * height


def block(lines: list[list[Word]], start: int, step: int) -> list[list[Word]]:
    """Consecutive lines of a table from 'start' in direction 'step' (+1 down, -1 up); header lines on the caption side are included"""
    selected: list[list[Word]] = []
    index = start
    spacing: Optional[float] = None  # smallest line distance within the data
    data_started = False
    while 0 <= index < len(lines):
        line = lines[index]
        if selected:
            gap = abs(line[0].top - selected[-1][0].top)
            limit = 2.6 * spacing if spacing is not None else 40.0  # header lines may be spaced unevenly
            if gap > limit:
                break
            if data_started and tabular(line) and tabular(selected[-1]):
                spacing = gap if spacing is None else min(spacing, gap)
        if selected and data_started and step > 0 and superscripts_only(line, selected[-1]):
            selected[-1] = sorted(selected[-1] + line, key=lambda w: w.x0)  # exponents set on a line of their own (10 with -8 below)
            index += step
            continue
        if tabular(line):
            data_started = True
        elif data_started:
            # a text line after the data: the table ended (going down), or the header line (going up, then the table ends);
            # in a reaction table a section heading ('Ionic Chemistry') followed by further reactions belongs to the table
            if step > 0 and not (any(reaction_row(entry) for entry in selected) and index + 1 < len(lines) and reaction_row(lines[index + 1])):
                break
            if step < 0:  # header going up: one or two close lines (symbols such as arrows may sit on a line of their own)
                headers = [entry for entry in selected if not tabular(entry)]
                if len(headers) >= 2 or (headers and abs(line[0].top - selected[-1][0].top) > 12.0):
                    break
        elif len(selected) > 6:
            break
        selected.append(line)
        index += step
    return selected if step > 0 else list(reversed(selected))


def columns(data: list[list[Word]]) -> list[tuple[float, float]]:
    """Column x-ranges: gaps in the union of the words of all data lines. In reaction tables the words of one cell (a reaction, a rate
    formula) are separated by spaces: there, gaps up to about a space (half the text height) belong to the cell"""
    spans = sorted((w.x0, w.x1) for line in data for w in line)
    heights = sorted(w.bottom - w.top for line in data for w in line)
    join = 0.6 * heights[len(heights) // 2] if heights and any(reaction_row(line) for line in data) else 2.0
    merged: list[list[float]] = []
    for x0, x1 in spans:
        if merged and x0 <= merged[-1][1] + join:
            merged[-1][1] = max(merged[-1][1], x1)
        else:
            merged.append([x0, x1])
    return [(a, b) for a, b in merged]


def cells(line: list[Word], ranges: list[tuple[float, float]]) -> list[str]:
    result = [''] * len(ranges)
    for word in line:
        centre = (word.x0 + word.x1) / 2
        index = min(range(len(ranges)), key=lambda i: 0.0 if ranges[i][0] - 1 <= centre <= ranges[i][1] + 1 else min(abs(centre - ranges[i][0]), abs(centre - ranges[i][1])))
        result[index] = (result[index] + ' ' + word.text).strip() if result[index] else word.text
    # digit groups of one number ('0.003 51') are joined
    return [re.sub(r'(?<=\d) (?=\d)', '', cell) for cell in result]


def split_row(line: list[Word]) -> list[str]:
    """Cells of one row of a reaction table: words closer than a wide gap (about a word space of the text, also around sub- and
    superscripts) belong to one cell, e.g. 'N2 + M → N + N + M' or '1.162×10−8 T−1.6 exp(-113 200/T)'"""
    height = sorted(w.bottom - w.top for w in line)[len(line) // 2]
    gap = max(12.0, 1.2 * height)
    result: list[str] = []
    end = None
    for word in line:
        if end is not None and word.x0 - end <= gap:
            # sub/superscripts (smaller words) are attached without a space: N2, N+, O+2
            small = word.bottom - word.top < 0.8 * height
            result[-1] += ('' if small else ' ') + word.text
        else:
            result.append(word.text)
        end = word.x1 if end is None else max(end, word.x1)
    return result


TEX_GLYPHS = {'(cid:0)': '−', '(cid:1)': '·', '(cid:2)': '×', '(cid:3)': '∗'}  # TeX symbol font positions without a character map


def tex_cleaned(cell: str) -> str:
    """Cells of a reaction table from a TeX PDF whose text layer keeps font positions: (cid:0) is a minus, (cid:2) a times sign, '!'
    the arrow, and ':' between digits the decimal point of TeX's math italic font (1:6 -> 1.6)"""
    for glyph, character in TEX_GLYPHS.items():
        cell = cell.replace(glyph, character)
    cell = re.sub(r'(?<=\S) ! (?=\S)', ' → ', cell)
    cell = re.sub(r'(?<=\d):(?=\d)', '.', cell)
    return re.sub(r'(?<=[×−]) (?=\d)|(?<=\d) (?=[−×])', '', cell)


def reaction_table(number: str, caption: str, page_number: int, rows: list[list[Word]], source: str) -> Table:
    """A reaction table as raw cells, row by row (reactions and rate formulas have no common column grid of single numbers)"""
    data = [[tex_cleaned(cell) for cell in split_row(line)] for line in rows if reaction_row(line)]  # not a page number ('9 of 20')
    width = max(len(row) for row in data)
    first = next(index for index, line in enumerate(rows) if reaction_row(line))
    header_lines = [split_row(line) for line in rows[:first] if not tabular(line)]  # not a section heading inside the table
    header = header_lines[-1] if header_lines else []
    header = (header + [''] * width)[:width]
    return Table(number, caption, [page_number], header, [row + [''] * (width - len(row)) for row in data], source)


def table_on_page(page: Any, number: str, use_ocr: bool) -> Optional[Table]:
    words = [] if use_ocr else text_words(page)
    source = 'text'
    if not words:
        words, source = ocr_words(page), 'ocr'
    all_words = words
    caption_text = ''
    rows: list[list[Word]] = []
    for caption, candidate_text in find_captions(all_words, number):
        caption_text = candidate_text
        # the caption's column of a two-column page; if no table is found there, the whole width (a table across the page, whose
        # columns may leave the middle free, e.g. reactions on the left and rate coefficients on the right)
        found = []  # (rows, number of data lines, number of columns) of the caption's column and of the whole width
        for words in (column_of_caption(all_words, caption, float(page.width)), all_words):
            lines = lines_of(words)
            caption_line = next(i for i, line in enumerate(lines) if caption in line)
            below = block(lines, caption_line + 1, +1)
            above = block(lines, caption_line - 1, -1)
            candidate = below if sum(tabular(line) for line in below) >= sum(tabular(line) for line in above) else above
            data_lines = [line for line in candidate if tabular(line)]
            found.append((candidate, len(data_lines), len(columns(data_lines)) if data_lines else 0))
        # the whole width wins when it has the same data lines with more columns: a table across the page whose middle is free
        # (Krishnakumar 1988, Table 6: Kr on the left half, Xe on the right) is not a two-column page
        column, width = found
        rows = width[0] if width[1] >= 2 and width[1] >= column[1] and width[2] > column[2] else (column[0] if column[1] >= 2 else width[0])
        if sum(tabular(line) for line in rows) >= 2:
            break
    else:
        return None
    data = [line for line in rows if tabular(line)]
    if any(reaction_row(line) for line in data):
        return reaction_table(number, caption_text, page.page_number, rows, source)
    ranges = columns(data)
    header_lines = [line for line in rows if not tabular(line)]
    header = [' '.join(part for part in parts if part) for parts in zip(*(cells(line, ranges) for line in header_lines), strict=False)] if header_lines else [''] * len(ranges)
    header += [''] * (len(ranges) - len(header))
    body = [cells(line, ranges) for line in data]
    # a label split into two columns (e.g. '∆E(eV' and ')'): columns without any number are joined to a label column on the left
    index = 1
    while index < len(header):
        if all(parse_number(row[index]) is None for row in body) and all(parse_number(row[index - 1]) is None for row in body):
            header[index - 1] = f'{header[index - 1]} {header[index]}'.strip()
            for row in body:
                row[index - 1] = f'{row[index - 1]} {row[index]}'.strip()
                del row[index]
            del header[index]
        else:
            index += 1
    return Table(number, caption_text, [page.page_number], header, body, source)


def extract_table(path: str, pages: list[int], number: str, use_ocr: bool = False) -> Table:
    """Table <number> on the given pages; continuations on following pages are joined"""
    pdfplumber = require_pdfplumber()
    table: Optional[Table] = None
    with pdfplumber.open(path) as pdf:
        for page_number in pages:
            if not 1 <= page_number <= len(pdf.pages):
                raise ExtractError(f'page {page_number} does not exist ({len(pdf.pages)} pages)')
            part = table_on_page(pdf.pages[page_number - 1], number, use_ocr)
            if part is None:
                continue
            if table is None:
                table = part
            elif len(part.rows[0]) == len(table.rows[0]):
                table.rows.extend(part.rows)
                table.pages.extend(part.pages)
            else:
                raise ExtractError(f'continuation of table {number} on page {page_number} has {len(part.rows[0])} instead of {len(table.rows[0])} columns')
    if table is None:
        raise ExtractError(f'table {number} not found on page(s) {", ".join(str(p) for p in pages)}')
    return table


# ----------------------------------------------------------------------------------------------------------------------------------
# Units from the header
# ----------------------------------------------------------------------------------------------------------------------------------
def header_unit(text: str) -> Optional[str]:
    """Unit in a column header: '(eV)' -> 'eV', '(10−17cm2)' -> '1e-17 cm^2', 'Å2' -> 'A^2'"""
    cleaned = text.translate(MINUS).replace('(cid:1)', '(').replace('(cid:2)', ')').replace(' ', '')
    match = re.search(r'10\^?(-?\d+)(cm\^?2|m\^?2|[ÅA]\^?2)', cleaned)
    if match:
        area = {'cm': 'cm^2', 'm': 'm^2'}.get(match.group(2).rstrip('^2').rstrip('2').rstrip('^'), 'A^2')
        return f'1e{match.group(1)} {area}'
    for pattern, unit in ((r'\(k?eV\)', None), (r'cm\^?2', 'cm^2'), (r'[ÅA]\^?2', 'A^2')):
        found = re.search(pattern, cleaned)
        if found:
            return unit or found.group(0).strip('()')
    return None

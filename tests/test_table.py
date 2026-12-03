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
import pathlib
import shutil

# ----------------------------------------------------------------------------------------------------------------------------------
# Third-party libraries
# ----------------------------------------------------------------------------------------------------------------------------------
import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pytest  # noqa: E402
import yaml  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

# ----------------------------------------------------------------------------------------------------------------------------------
# Local imports
# ----------------------------------------------------------------------------------------------------------------------------------
from piclas_db.extract.table import ExtractError, Word, extract_table, header_unit, parse_number  # noqa: E402
from piclas_db.literature import find_extraction, read_extraction  # noqa: E402
from piclas_db.piclas_db import main  # noqa: E402
from piclas_db.store import Store  # noqa: E402
# ==================================================================================================================================
# Synthetic pages in the style of journal papers (invented values): a two-column page with a table that continues on the next page,
# and a single-column page with a parameter table whose caption is below it

ROWS_1 = [('0.5', '1.25'), ('1', '2.5'), ('2', '0.056 5'), ('5', '9.70E−07')]
ROWS_2 = [('10', '3.75'), ('20', '4.5')]
PARAMETERS = [('a1', '10.082', '33.777'), ('a2', '9.5185(-4)∗', '62.880'), ('a3', '−2.7993', '−11.310')]


def text(figure: plt.Figure, x: float, y: float, content: str) -> None:
    figure.text(x / 612, 1 - y / 792, content, fontsize=9, family='DejaVu Sans')


def table_page(figure: plt.Figure, caption: str, rows: list[tuple[str, str]], header: bool) -> None:
    text(figure, 60, 60, caption)
    y = 80.0
    if header:
        text(figure, 70, y, 'Energy')
        text(figure, 150, y, 'Cross section')
        text(figure, 70, y + 11, '(eV)')
        text(figure, 150, y + 11, '(10−16 cm2)')
        y += 30
    for energy, value in rows:
        text(figure, 75, y, energy)
        text(figure, 160, y, value)
        y += 12
    for line in range(12):  # right column: running text, never crossing the middle of the page
        text(figure, 330, 60 + 12 * line, 'running text in the right column')
    text(figure, 60, 400, 'Running text below the table in the left column.')


@pytest.fixture
def paper(tmp_path: pathlib.Path) -> pathlib.Path:
    plt.rcParams['pdf.fonttype'] = 42
    path = tmp_path / 'paper.pdf'
    with PdfPages(path) as pdf:
        figure = plt.figure(figsize=(8.5, 11))
        table_page(figure, 'TABLE 3. Recommended values of the test cross section', ROWS_1, header=True)
        pdf.savefig(figure)
        figure = plt.figure(figsize=(8.5, 11))
        table_page(figure, 'TABLE 3. Recommended values of the test cross section—Continued', ROWS_2, header=True)
        pdf.savefig(figure)
        figure = plt.figure(figsize=(8.5, 11))
        text(figure, 60, 100, 'Transition')
        text(figure, 160, 100, '1s → 2s')
        text(figure, 260, 100, '1s → 2p')
        for index, (label, first, second) in enumerate(PARAMETERS):
            text(figure, 60, 120 + 12 * index, label)
            text(figure, 160, 120 + 12 * index, first)
            text(figure, 260, 120 + 12 * index, second)
        text(figure, 60, 170, 'Table 2: Values of parameters a i in Eq. (5) for the test transitions.')
        text(figure, 60, 230, 'A long line of running text that crosses the middle of this single column page from left to right.')
        pdf.savefig(figure)
    plt.close('all')
    return path


def test_numbers_and_units() -> None:
    assert parse_number('9.70E−07') == pytest.approx(9.7e-7)
    assert parse_number('9.5185(-4)∗') == pytest.approx(9.5185e-4)
    assert parse_number('−2.7993') == pytest.approx(-2.7993)
    assert parse_number('-') is None and parse_number('a 1') is None
    assert header_unit('Cross section (cid:1)10−17 cm2(cid:2)') == '1e-17 cm^2'
    assert header_unit('Energy (cid:1)eV(cid:2)') == 'eV'
    assert header_unit('(keV)') == 'keV'
    assert header_unit('σ (Å2)') == 'A^2'
    assert header_unit('Transition') is None


def test_two_column_table_with_continuation(paper: pathlib.Path) -> None:
    table = extract_table(str(paper), [1, 2], '3')
    assert table.pages == [1, 2] and table.source == 'text'
    assert [row[0] for row in table.rows] == ['0.5', '1', '2', '5', '10', '20']
    assert table.rows[2][1] == '0.0565'  # digit groups joined
    assert header_unit(table.header[0]) == 'eV' and header_unit(table.header[1]) == '1e-16 cm^2'
    assert all('running' not in cell for row in table.rows for cell in row)  # other column and text below excluded


def test_parameter_table_caption_below(paper: pathlib.Path) -> None:
    table = extract_table(str(paper), [3], '2')
    assert [row[0] for row in table.rows] == ['a1', 'a2', 'a3']
    assert parse_number(table.rows[1][1]) == pytest.approx(9.5185e-4)
    assert table.header[0] == 'Transition' and '2s' in table.header[1]
    with pytest.raises(ExtractError, match='not found'):
        extract_table(str(paper), [3], '7')
    with pytest.raises(ExtractError, match='does not exist'):
        extract_table(str(paper), [9], '2')


@pytest.mark.skipif(shutil.which('tesseract') is None, reason='Tesseract not installed')
def test_scanned_table(paper: pathlib.Path, tmp_path: pathlib.Path) -> None:
    import pdfplumber  # noqa: PLC0415

    with pdfplumber.open(paper) as pdf:
        image = pdf.pages[0].to_image(resolution=300).original.convert('RGB')
    scan = tmp_path / 'scan.pdf'
    image.save(scan, resolution=300)
    table = extract_table(str(scan), [1], '3')
    assert table.source == 'ocr'
    values = [parse_number(row[1]) for row in table.rows]
    assert values[:2] == [pytest.approx(1.25), pytest.approx(2.5)]


def test_command(paper: pathlib.Path, tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv('PICLAS_DB_STORE', str(tmp_path / 'store'))
    assert main(['import', str(paper), '--literature', 'test-2008', '--doi', '10.0000/test']) == 0
    output = tmp_path / 'work'
    assert main(['extract', 'test-2008', '--page', '1-2', '--table', '3', '--by', 'tester', '-o', str(output)]) == 0
    assert (output / 'table3-raw.csv').read_text().startswith('Energy')  # the raw copy, named like that of a rate table
    raw = yaml.safe_load((output / 'table3-raw.extraction.yaml').read_text())
    assert raw['raw_table'] is True and raw['data'] == 'table3-raw.csv'
    record = yaml.safe_load((output / 'table3-c1.extraction.yaml').read_text())
    assert record['derived_from'].startswith('literature/test-2008/table3-raw@')
    assert record['method'] == 'text' and record['source']['table'] == '3' and record['source']['page'] == '1, 2'
    assert record['columns']['cross_section']['unit'] == '1e-16 cm^2'
    assert main(['literature', 'add', '-n', str(output / 'table3-c1.extraction.yaml')]) == 0  # the dry run draws the series
    assert (output / 'table3-c1.check.pdf').read_bytes().startswith(b'%PDF')
    assert main(['literature', 'add', str(output / 'table3-c1.extraction.yaml')]) == 0
    review = tmp_path / 'review'  # the review of the stored series: checkout, checklist (terminal, Markdown, all pending)
    assert main(['literature', 'checkout', 'test-2008/table3-c1', '-o', str(review)]) == 0
    assert (review / 'table3-c1.csv').exists() and yaml.safe_load((review / 'table3-c1.extraction.yaml').read_text())['data'] == 'table3-c1.csv'
    assert main(['literature', 'add', '-n', str(review / 'table3-c1.extraction.yaml')]) == 0  # the checked-out copy checks like the original
    capsys.readouterr()
    assert main(['literature', 'checklist', 'test-2008/table3-c1']) == 0
    text = capsys.readouterr().out
    assert '1. Get the current store' in text and 'Check units, energy frame and assignment' in text and '☐ ' in text
    assert main(['literature', 'checklist', 'test-2008/table3-c1', '--markdown', '-o', str(tmp_path / 'issue.md')]) == 0
    issue = (tmp_path / 'issue.md').read_text()
    assert issue.startswith('## Review: test-2008/table3-c1') and '- [ ] ' in issue and '```bash\npiclas-db fetch' in issue and '--approve' in issue
    assert main(['literature', 'checklist', '--pending', '--markdown', '-o', str(tmp_path / 'issues')]) == 0
    assert (tmp_path / 'issues' / 'test-2008--table3-c1.md').exists()
    data = read_extraction(find_extraction(Store(tmp_path / 'store'), 'test-2008/table3-c1'))
    assert np.allclose(data[:, 1], np.array([1.25, 2.5, 0.0565, 9.7e-7, 3.75, 4.5]) * 1e-20)
    capsys.readouterr()
    assert main(['extract', 'test-2008', '--page', '3', '--table', '2', '-o', str(output)]) == 0
    assert 'parameter table' in capsys.readouterr().out
    assert main(['extract', 'test-2008', '--page', '3', '--table', '9', '-o', str(output)]) == 1


def test_redo_table(paper: pathlib.Path, tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv('PICLAS_DB_STORE', str(tmp_path / 'store'))
    assert main(['import', str(paper), '--literature', 'test-2008', '--doi', '10.0000/test']) == 0
    output = tmp_path / 'work'
    assert main(['extract', 'test-2008', '--page', '1-2', '--table', '3', '-o', str(output)]) == 0
    assert main(['literature', 'add', '-n', str(output / 'table3-c1.extraction.yaml')]) == 0  # the dry run draws the series
    assert (output / 'table3-c1.check.pdf').read_bytes().startswith(b'%PDF')
    assert main(['literature', 'add', str(output / 'table3-c1.extraction.yaml')]) == 0
    review = tmp_path / 'review'  # the review of the stored series: checkout, checklist (terminal, Markdown, all pending)
    assert main(['literature', 'checkout', 'test-2008/table3-c1', '-o', str(review)]) == 0
    assert (review / 'table3-c1.csv').exists() and yaml.safe_load((review / 'table3-c1.extraction.yaml').read_text())['data'] == 'table3-c1.csv'
    assert main(['literature', 'add', '-n', str(review / 'table3-c1.extraction.yaml')]) == 0  # the checked-out copy checks like the original
    capsys.readouterr()
    assert main(['literature', 'checklist', 'test-2008/table3-c1']) == 0
    text = capsys.readouterr().out
    assert '1. Get the current store' in text and 'Check units, energy frame and assignment' in text and '☐ ' in text
    assert main(['literature', 'checklist', 'test-2008/table3-c1', '--markdown', '-o', str(tmp_path / 'issue.md')]) == 0
    issue = (tmp_path / 'issue.md').read_text()
    assert issue.startswith('## Review: test-2008/table3-c1') and '- [ ] ' in issue and '```bash\npiclas-db fetch' in issue and '--approve' in issue
    assert main(['literature', 'checklist', '--pending', '--markdown', '-o', str(tmp_path / 'issues')]) == 0
    assert (tmp_path / 'issues' / 'test-2008--table3-c1.md').exists()
    capsys.readouterr()
    assert main(['extract', '--redo', 'test-2008/table3-c1', '-o', str(tmp_path / 'redo')]) == 0
    assert '6 points, identical' in capsys.readouterr().out


def test_formula_with_parameters_from_table(paper: pathlib.Path, tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv('PICLAS_DB_STORE', str(tmp_path / 'store'))
    assert main(['import', str(paper), '--literature', 'test-2003', '--reference', 'A. Author, Report (2003)']) == 0
    work = tmp_path / 'work'
    assert main(['extract', 'test-2003', '--page', '3', '--table', '2', '-o', str(work)]) == 0
    record = yaml.safe_load((work / 'table2.extraction.yaml').read_text())
    assert record['parameter_table'] is True and record['data'] == 'table2-table.csv'
    assert main(['literature', 'add', str(work / 'table2.extraction.yaml')]) == 0

    # one formula per column: parameters a1, a2 from the column '1s -> 2p' (the second value column)
    assert main(['literature', 'template', 'test-2003', 'fit', '--page', '3', '--equation', '5', '--formula', '--parameters-from', 'test-2003/table2', '--column', '2', '-o', str(work)]) == 0
    formula = yaml.safe_load((work / 'fit.formula.yaml').read_text())
    assert formula['parameters_from'] == {'table': 'test-2003/table2', 'column': 2, 'rows': {}}
    formula.update({'expression': 'a1 + a2 * E + c', 'parameters': {'c': 1.0}, 'range': [1.0, 10.0], 'points': 5})
    (work / 'fit.formula.yaml').write_text(yaml.safe_dump(formula))
    assert main(['literature', 'add', str(work / 'fit.extraction.yaml')]) == 0
    stored = find_extraction(Store(tmp_path / 'store'), 'test-2003/fit')
    resolved = stored.meta['extraction']['formula']
    assert resolved['parameters'] == {'c': 1.0, 'a1': pytest.approx(33.777), 'a2': pytest.approx(62.880)}
    assert resolved['parameters_from']['sha256'] == find_extraction(Store(tmp_path / 'store'), 'test-2003/table2').meta['sha256']
    data = read_extraction(stored)
    assert np.allclose(data[:, 1], (33.777 + 62.880 * data[:, 0] + 1.0) * 1.0e-20)

    # errors: unknown row, unknown column, a table that is not a parameter table
    for change, message in (
        ({'expression': 'a9 * E'}, 'parameter a9'),
        ({'parameters_from': {'table': 'test-2003/table2', 'column': 'nope'}}, 'column'),
        ({'parameters_from': {'table': 'test-2003/table2', 'column': 7}}, 'column 7'),
    ):
        (work / 'fit.formula.yaml').write_text(yaml.safe_dump({**formula, **change}))
        assert main(['literature', 'add', str(work / 'fit.extraction.yaml')]) == 1
        assert message in capsys.readouterr().out
    assert main(['extract', 'test-2003', '--page', '1-2', '--table', '3', '-o', str(work)]) == 0
    assert main(['literature', 'add', str(work / 'table3-c1.extraction.yaml')]) == 0
    (work / 'fit.formula.yaml').write_text(yaml.safe_dump({**formula, 'parameters_from': {'table': 'test-2003/table3-c1', 'column': 1}}))
    assert main(['literature', 'add', str(work / 'fit.extraction.yaml')]) == 1
    assert 'not a parameter table' in capsys.readouterr().out


def reaction_paper(path: pathlib.Path) -> None:
    """A reaction table across the page (invented rows in the layout of Farbar and Boyd 2008): reactions on the left of the middle,
    rate coefficients on the right, a section heading inside, a page number below"""
    plt.rcParams['pdf.fonttype'] = 42
    rows = [('1M', 'Tx + M → Q + Q + M', '1.162×10−8 T−1.6 exp(-113 200/T)'), ('1MB', 'Q + Q + M → Tx + M', '5.691×10−40 T−1.6')]
    more = [('2F', 'Q + Tx → Tx+ + E−', '3.387×10−17 exp(-67 700/T)')]
    with PdfPages(path) as pdf:
        figure = plt.figure(figsize=(8.5, 11))
        text(figure, 190, 60, 'Table 2: Reaction rate coefficients of the invented test species in m3/molecule/s.')
        text(figure, 140, 80, 'Number')
        text(figure, 220, 80, 'Reaction')
        text(figure, 360, 80, 'Rate Coefficient')
        y = 95.0
        for label, reaction, rate in rows:
            text(figure, 140, y, label)
            text(figure, 190, y, reaction)
            text(figure, 330, y, rate)
            y += 14
        text(figure, 220, y, 'Ion chemistry')
        y += 14
        for label, reaction, rate in more:
            text(figure, 140, y, label)
            text(figure, 190, y, reaction)
            text(figure, 330, y, rate)
        text(figure, 300, 700, '9 of 20')
        pdf.savefig(figure)
    plt.close('all')


def test_reaction_table(tmp_path: pathlib.Path) -> None:
    from piclas_db.extract.table import reaction_row, tex_cleaned  # noqa: PLC0415

    path = tmp_path / 'reactions.pdf'
    reaction_paper(path)
    table = extract_table(str(path), [1], '2')
    assert table.header == ['Number', 'Reaction', 'Rate Coefficient']
    assert [row[0] for row in table.rows] == ['1M', '1MB', '2F']  # the heading and the page number are not rows
    assert table.rows[0][1] == 'Tx + M → Q + Q + M' and table.rows[0][2].startswith('1.162×10−8')
    assert tex_cleaned('1.162(cid:2)10 (cid:0)8 T (cid:0)1:6') == '1.162×10−8 T −1.6' and tex_cleaned('N2 + M ! N + N + M') == 'N2 + M → N + N + M'
    assert not reaction_row([])  # nothing to look at


def test_reaction_table_to_rate_table(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """extract --table --rates: raw copy (table2-raw) and rate table (table2-rates-air) with records; literature add -n, add, list"""
    monkeypatch.setenv('PICLAS_DB_STORE', str(tmp_path / 'store'))
    reaction_paper(tmp_path / 'reactions.pdf')
    assert main(['import', str(tmp_path / 'reactions.pdf'), '--literature', 'test-2008', '--doi', '10.0000/test', '--reference', 'A. Author, J. Test 1, 1 (2008)']) == 0
    work = tmp_path / 'work'
    assert main(['extract', 'test-2008', '--page', '1', '--table', '2', '--rates', 'air', '--chemistry-model', 'Test2008', '-o', str(work), '--by', 'tester']) == 0
    out = capsys.readouterr().out
    assert '3 row(s) converted' in out and 'unit of C: m^3/(molecule s)' in out and 'M taken as molecules' in out
    assert sorted(path.name for path in work.iterdir()) == ['table2-rates-air.csv', 'table2-rates-air.extraction.yaml', 'table2-raw.csv', 'table2-raw.extraction.yaml']
    rows = [line for line in (work / 'table2-rates-air.csv').read_text().splitlines() if not line.startswith('#')]
    assert rows[1] == '1M,Tx + M -> Q + Q + M,molecules,1.162e-08,-1.6,113200,T' and rows[3] == '2F,Q + Tx -> Tx+ + e-,,3.387e-17,0.0,67700,T'
    record = yaml.safe_load((work / 'table2-rates-air.extraction.yaml').read_text())
    assert record['derived_from'].startswith('literature/test-2008/table2-raw@') and record['quantity']['mixture'] == 'air'
    assert main(['literature', 'add', '-n', str(work / 'table2-rates-air.extraction.yaml')]) == 0
    out = capsys.readouterr().out
    assert 'valid: literature/test-2008/table2-rates-air (p. 1, table 2): 3 rows' in out
    assert out.index('table2-raw.extraction.yaml') < out.index('literature add ' + str(work / 'table2-rates-air.extraction.yaml'))  # the raw copy first
    assert main(['literature', 'add', str(work / 'table2-raw.extraction.yaml')]) == 0
    assert main(['literature', 'add', str(work / 'table2-rates-air.extraction.yaml')]) == 0
    capsys.readouterr()
    assert main(['literature', 'list']) == 0
    out = capsys.readouterr().out
    monkeypatch.setenv('COLUMNS', '200')  # a usual terminal: one line per entry
    assert main(['literature', 'list']) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    raw = next(line for line in lines if 'table2-raw@' in line)
    rates_line = next(line for line in lines if 'table2-rates-air@' in line)
    assert 'raw copy' in raw and '│    3 │' in raw and 'rate table (air), Test2008' in rates_line and '! pending' in rates_line
    assert lines[0].startswith('┌') and '2 extraction(s): 0 approved, 2 pending' in out
    assert '  review:' in out and '--pending --markdown -o issues/' in out and out.count('  # ') >= 4  # four commands, each explained
    assert '│ DOI ' in lines[1] and '│ Citation ' in lines[1]  # two columns
    assert main(['literature', 'list', 'test-2008']) == 0 and main(['literature', 'list', 'no-such-paper']) == 1  # one paper; unknown


def test_rate_conversion() -> None:
    from piclas_db import rates  # noqa: PLC0415

    assert rates.parse_rate('1.162×10−8T−1.6exp(-113 200/T)') == pytest.approx((1.162e-8, -1.6, 113200.0))
    assert rates.parse_rate('2.9 × 10−10 exp(−174/T)') == pytest.approx((2.9e-10, 0.0, 174.0))
    assert rates.parse_rate('4.980×10−8 T −1.6 exp(-113,200/T)') == pytest.approx((4.98e-8, -1.6, 113200.0))
    for misprint in ('1.660×10−18T0.500exp(-77 2000/T)', '4.9T0.5VSAPMCb'):
        with pytest.raises(rates.RateError):
            rates.parse_rate(misprint)
    assert rates.convert_reaction('N+2 + E− → N + N') == ('N2+ + e- -> N + N', '', None)
    assert rates.convert_reaction('N + E− → N+ + 2E−')[0] == 'N + e- -> N+ + e- + e-'
    assert 'one side only' in str(rates.convert_reaction('N2 + E− → N + N + A')[2])  # Boyd 2007, 1E as printed
    assert rates.printed_unit('rates in m3/molecule/s.') == 'm^3/(molecule s)' and rates.printed_unit('k (cm3 molecule−1 s−1)') == 'cm^3/(molecule s)'
    converted, problems = rates.convert_table(['No', 'Reaction', 'k'], [['R1', 'Fe + O3 → FeO + O2', '2.9 × 10−10 exp(−174/T)'], ['R10', 'Fe(OH)2 + H → FeOH + H2 O', '3.3 × 10−10']])
    assert [row.row for row in converted] == ['R1'] and problems[0].startswith('R10: ')


def column_paper(path: pathlib.Path) -> None:
    """A reaction table with columns (invented, in the layout of Park 2001): two halves side by side, C with superscript exponents
    (mathtext), third-body sub-rows, the controlling temperature as a column; a reaction whose sub-rows continue in the right half"""
    plt.rcParams['pdf.fonttype'] = 42
    with PdfPages(path) as pdf:
        figure = plt.figure(figsize=(8.5, 11))
        text(figure, 60, 60, 'Table 5    Reaction rate coefficients of invented species')
        for x0 in (40, 320):
            for dx, header in ((0, 'Reaction'), (70, 'M'), (100, 'C'), (150, 'n'), (185, 'Tr'), (230, 'Ta')):
                text(figure, x0 + dx, 80, header)
        rows_left = [('1) Tx2 + M → Tx + Tx + M', None), ('Tx', r'$3.0^{22}$', '−1.6', '113,200', 'T'), ('Qq2', r'$7.0^{21}$', '−1.6', '113,200', 'T'), ('2) Qq2 + M → Qq + Qq + M', None)]
        rows_right = [('Tx', r'$1.0^{22}$', '−1.5', '59,360', 'Tv'), ('Qq2', r'$2.0^{21}$', '−1.5', '59,360', 'Tv'), ('3) Tx + Qq → TxQq+ + e−', None)]
        for x0, rows in ((40, rows_left), (320, rows_right)):
            y = 96.0
            for row in rows:
                if row[1] is None:
                    text(figure, x0, y, row[0])
                else:
                    for dx, cell in zip((70, 100, 150, 185, 230), row, strict=True):
                        text(figure, x0 + dx, y, cell)
                y += 14
        for dx, cell in zip((100, 150, 185, 230), (r'$5.3^{12}$', '0', '31,900', 'T'), strict=True):
            text(figure, 320 + dx, 110 + 28, cell)
        pdf.savefig(figure)
    plt.close('all')


def test_column_table(tmp_path: pathlib.Path) -> None:
    """Character-level reading (exponents by size and position) and the column converter: halves, sub-rows, roles, continuation"""
    from piclas_db.extract import reactions  # noqa: PLC0415

    path = tmp_path / 'columns.pdf'
    column_paper(path)
    lines, caption, pages = reactions.table_lines(str(path), [1], ['5'])
    assert caption.startswith('Table 5') and pages == [1]
    result = reactions.convert_columns(lines)
    rows = {(row.reaction, row.third_body): (row.C, row.n, row.Td, row.Tx) for row in result.converted}
    assert rows[('Tx2 + M -> Tx + Tx + M', 'Tx')] == pytest.approx((3.0e22, -1.6, 113200.0, 'T'))  # type: ignore[arg-type]
    assert rows[('Qq2 + M -> Qq + Qq + M', 'Qq2')][:3] == pytest.approx((2.0e21, -1.5, 59360.0))  # continued in the right half
    assert rows[('Qq2 + M -> Qq + Qq + M', 'Qq2')][3] == 'Tv'
    assert ('Tx + Qq -> TxQq+ + e-', '') in rows and not result.problems


def test_reading_helpers() -> None:
    from piclas_db.extract import reactions  # noqa: PLC0415
    from piclas_db.extract.table import glyph  # noqa: PLC0415
    from piclas_db.rates import convert_reaction  # noqa: PLC0415

    assert reactions.split_reaction_text('N2+M⇌N+N+M') == 'N2 + M → N + N + M'
    assert reactions.split_reaction_text('N+N→N+2+e−') == 'N + N → N+2 + e−'  # N+2: the charge printed before the subscript
    assert reactions.split_reaction_text('C+e−→C++2e−') == 'C + e− → C+ + 2e−'
    assert reactions.coefficient('6.170·10^−9') == pytest.approx(6.17e-9) and reactions.coefficient('4.40+16') == pytest.approx(4.4e16)
    assert reactions.header_role('A, cc/mol/s') == 'C' and reactions.header_role('Df;i') == 'Td' and reactions.header_role('Third body, M') == 'M'
    assert reactions.header_role('kf =ATne−Ta=T') == 'skip' and reactions.third_bodies('EnhancedrateforM=N,C,H') == 'N, C, H'
    assert glyph({'text': '(cid:4)', 'fontname': 'ABCDEF+AdvP49C2A1'}) == '⇌' and glyph({'text': '¡', 'fontname': 'X+RealpageACS4'}) == '−'
    assert glyph({'text': '(cid:9)', 'fontname': 'Other'}, {'(cid:9)': '→'}) == '→'
    assert 'not balanced (H: 5 -> 3)' in str(convert_reaction('CH3 + CH2 ⇌ C2H2 + H')[2])  # Gökçen 2007, row 25 as printed
    assert reactions.ocr_cleaned('1,60') == '1.60' and reactions.ocr_cleaned('113,200') == '113,200' and reactions.ocr_cleaned('N2+M—~N') == 'N2+M→N'


def test_scan_repairs() -> None:
    """Systematic OCR errors of scanned reaction tables translated and marked with '?' (Park 1993/1994 cells)"""
    from piclas_db.extract import reactions  # noqa: PLC0415

    assert [reactions.scan_species(text) for text in ('N', 'N,', 'O*', 'Nt', 'NO*', 'N%', 'e~')] == ['N', 'N2?', 'O+?', 'N+?', 'NO+?', 'N%?', 'e-?']
    assert reactions.scan_reaction('N,+M—>N+N4+M') == 'N2+M→N+N+M?' and reactions.scan_reaction('NO+M>O+O+M') == 'NO+M→O+O+M'
    label, reaction, rest = reactions.reaction_part([Word('N2+M→N+N+M?', 0, 50, 0, 10), Word('N', 60, 65, 0, 10), Word('3.0^22?', 90, 110, 0, 10)])
    assert (label, reaction, [w.text for w in rest]) == ('', 'N2 + M → N + N + M?', ['N', '3.0^22?'])  # the cell alone, not glued to M
    label, reaction, rest = reactions.reaction_part([Word('24)N+N→N+2', 0, 50, 0, 10), Word('+e−', 52, 60, 0, 10), Word('4.4^7', 90, 110, 0, 10)])
    assert (label, reaction, [w.text for w in rest]) == ('24', 'N + N → N+2 + e−', ['4.4^7'])  # continued in the next word (Park 2001)


def test_halves_side_by_side() -> None:
    """A data table printed in two halves side by side (Man et al. 1987, Table 4): recognised by the repeated header, stacked"""
    from piclas_db.commands.extract import halves_stacked  # noqa: PLC0415
    from piclas_db.extract.table import Table  # noqa: PLC0415

    header = ['Mean electron energy E (eV)', 'Measured cross section Q (10-"cm2)', 'Total error in Q (%)', 'Mean electron energy E (eV)', 'Measured cross section Q (10-16 cm2)', 'Total error in Q (%)']
    rows = [['20.5', '0.022', '6', '93', '2.021', '4.1'], ['21', '0.047', '6', '96', '1.997', '4.1'], ['21.5', '0.100', '6', '', '', '']]
    stacked = halves_stacked(Table('4', 'Table 4', [8], header, rows, 'text'))
    assert stacked is not None and [row[0] for row in stacked.rows] == ['20.5', '21', '21.5', '93', '96']  # empty cells dropped
    assert stacked.header[1] == 'Measured cross section Q (10-16 cm2)'  # the header with the readable unit
    assert halves_stacked(Table('1', 'Table 1', [1], ['E', 'Q1', 'Q2', 'Q3'], [['1', '2', '3', '4']], 'text')) is None  # no repeated header


def test_options_for_unbalanced_rows(tmp_path: pathlib.Path) -> None:
    """An unbalanced row: the three options (keep, correct, leave out) written out with their commands"""
    from piclas_db.commands.extract import rate_table_report  # noqa: PLC0415
    from piclas_db.extract.table import Table  # noqa: PLC0415
    from piclas_db.rates import Converted, convert_reaction  # noqa: PLC0415

    reaction, body, note = convert_reaction('CH3 + CH2 ⇌ C2H2 + H')
    row = Converted('25', reaction, body, 4.22e13, 0.0, 0.0, note)
    table = Table('2', 'Table 2', [3], ['No', 'Reaction', 'A'], [['25', 'CH3 + CH2 ⇌ C2H2 + H', '4.22 × 10^13']], 'text')
    report = rate_table_report(tmp_path / 't.extraction.yaml', tmp_path / 'r.extraction.yaml', table, [row], [], 'cm^3/(mol s)', 'X')
    assert 'a) keep as printed' in report and 'b) correct it' in report and 'c) leave it out' in report
    assert 'literature note' in report and 'set 25 "reaction=' in report and 'delete 25 --note' in report
    assert 'shows "–" (no such reaction) in the last column of row 25' in report and '--compare <database.h5>' in report


def test_rates_for_some_rows(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """extract --rates --rows: only the rows asked for are converted and checked; the record says so; an unknown row is an error"""
    monkeypatch.setenv('PICLAS_DB_STORE', str(tmp_path / 'store'))
    reaction_paper(tmp_path / 'reactions.pdf')
    assert main(['import', str(tmp_path / 'reactions.pdf'), '--literature', 'test-2008', '--doi', '10.0000/test', '--reference', 'A. Author, J. Test 1, 1 (2008)']) == 0
    work = tmp_path / 'work'
    assert main(['extract', 'test-2008', '--page', '1', '--table', '2', '--rates', 'air', '--rows', '1M,2F', '-o', str(work), '--by', 'tester']) == 0
    assert '2 row(s) converted' in capsys.readouterr().out
    rows = [line.split(',')[0] for line in (work / 'table2-rates-air.csv').read_text().splitlines() if line and not line.startswith(('#', 'row'))]
    assert rows == ['1M', '2F'] and 'only rows 1M, 2F of table 2 entered' in (work / 'table2-rates-air.extraction.yaml').read_text()
    assert main(['extract', 'test-2008', '--page', '1', '--table', '2', '--rates', 'air', '--rows', '1M,9X', '-o', str(tmp_path / 'w2'), '--by', 'tester']) == 1
    assert 'row(s) 9X not in table 2 (its rows: 1M, 1MB, 2F)' in capsys.readouterr().out


def test_series_report(tmp_path: pathlib.Path) -> None:
    """extract --table for a data table: error columns flagged with the command to delete them, a garbled power of ten in the unit,
    the missing assignment, and the next commands for the series to keep"""
    from piclas_db.commands.extract import series_report  # noqa: PLC0415
    from piclas_db.extract.table import Table  # noqa: PLC0415

    table = Table('4', 'Table 4', [8], ['E (eV)', 'Measured cross section Q (10-"cm2)', 'Total error in Q (%)'], [], 'text')
    records = [
        {'columns': {'energy': {'unit': 'eV'}, 'cross_section': {'unit': 'cm^2'}}, 'quantity': {'assignment': {}}},
        {'columns': {'energy': {'unit': 'eV'}, 'cross_section': {'unit': '1e-16 cm^2'}}, 'quantity': {'assignment': {}}},
    ]
    report = series_report(tmp_path, table, [('table4-c1', 1, 103, records[0]), ('table4-c2', 2, 103, records[1])])
    assert 'table4-c2: 103 values, an error column' in report and f'rm {tmp_path}/table4-c2.csv' in report
    assert 'power of ten the text layer garbled' in report and 'no assignment yet' in report
    assert f'piclas-db literature add -n {tmp_path}/table4-c1.extraction.yaml' in report and 'table4-c2.extraction.yaml\n    piclas-db literature add' not in report


def test_table_across_the_page_with_empty_cells_and_decreasing_energies(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """In the style of Krishnakumar and Srivastava 1988, Table 6 (invented values): Kr columns on the left half, Xe on the right with
    the middle of the page free, '—' where an ion is not formed, energies from high to low, one unit over all columns"""
    plt.rcParams['pdf.fonttype'] = 42
    path = tmp_path / 'paper.pdf'
    columns = [40, 85, 125, 165, 210, 330, 375, 420, 465, 515]
    header = ['Energy', 'Kr+', 'Kr2+', 'Kr (total)', 'Kr3+', 'Xe+', 'Xe2+', 'Xe3+', 'Xe (total)', 'Xe4+']
    rows = [
        ('1000', '105.0', '7.50', '113.8', '1.21', '140.0', '16.2', '8.61', '164.8', '3.98'),
        ('500', '165.6', '11.8', '177.4', '1.32', '211.1', '22.4', '13.2', '246.7', '5.23'),
        ('35', '319.8', '—', '319.8', '—', '433.3', '0.726', '—', '434.0', '—'),
        ('20', '106.6', '—', '106.6', '—', '207.4', '—', '—', '207.4', '—'),
        ('15', '7.6', '—', '7.6', '—', '55.3', '—', '—', '55.3', '—'),
    ]
    with PdfPages(path) as pdf:
        figure = plt.figure(figsize=(8.5, 11))
        text(figure, 150, 60, 'Table 6. Partial and total ionisation cross sections of Kr and Xe.')
        text(figure, 280, 78, 'σ(×10−18 cm2)')
        for x, label in zip(columns, header, strict=True):
            text(figure, x, 92, label)
        for line, row in enumerate(rows):
            for x, value in zip(columns, row, strict=True):
                text(figure, x, 108 + 12 * line, value)
        for line in range(10):
            text(figure, 40, 220 + 12 * line, 'Running text of the paper below the table, in one column across the whole width of the page.')
        pdf.savefig(figure)
    plt.close('all')
    table = extract_table(str(path), [1], '6')
    assert len(table.header) == 10 and len(table.rows) == 5  # both halves, the rows with '—' too
    store = tmp_path / 'store'
    monkeypatch.setenv('PICLAS_DB_STORE', str(store))
    assert main(['import', str(path), '--literature', 'krishnakumar-1988', '--doi', '10.1088/0953-4075/21/6/014', '--no-lookup']) == 0
    assert main(['extract', 'krishnakumar-1988', '--page', '1', '--table', '6', '-o', str(tmp_path / 'out'), '--color', 'never']) == 0
    out = capsys.readouterr().out
    assert 'energies printed decreasing (1000 -> 15)' in out and 'unit 1e-18 cm^2 of the header over all columns' in out
    xe = (tmp_path / 'out' / 'table6-c5.csv').read_text()
    assert xe.splitlines()[2] == '15.0,55.3' and xe.splitlines()[-1] == '1000.0,140.0'  # increasing energies
    record = yaml.safe_load((tmp_path / 'out' / 'table6-c5.extraction.yaml').read_text())
    assert record['columns']['cross_section']['unit'] == '1e-18 cm^2' and record['quantity']['description'].endswith('column "Xe+"')


def test_implausible_area(tmp_path: pathlib.Path) -> None:
    """140 'cm^2' (the header lost its 10^-18) is no cross section; 140 '1e-18 cm^2' is"""
    from piclas_db.commands.extract import implausible_area  # noqa: PLC0415

    series = tmp_path / 'c6.csv'
    series.write_text('# table 6, column 6\nenergy,cross_section\n15.0,55.3\n1000.0,140.0\n')
    assert 'no cross sections' in str(implausible_area(series, 'cm^2'))
    assert implausible_area(series, '1e-18 cm^2') is None

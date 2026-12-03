# Data from papers

Many cross-sections exist only in papers (e.g. recommended values of a review, or fits). The `literature` provider stores the paper
as an original file and every dataset taken from it together with an **extraction record**: where the data comes from, how it was
obtained, with which version of piclas-db, how accurate it is and whether it has been reviewed. Only reviewed data are used by
`build`.

## Workflow

```bash
# 1. the paper (PDF) into the store; DOI, citation and key (first author and year, here yoon-2008) are found automatically
#    (see "DOI and citation" below); --literature KEY chooses the key
piclas-db import 1_2838023.pdf --literature

# 2. read the data automatically: tables, vector figures, scanned figures (see extract.md)
piclas-db extract yoon-2008 --page 15 --table 13 --by "Name" -o work/
#    -> work/table13-c1.csv + work/table13-c1.extraction.yaml (one per data column), filled in

# 3. store it: values and record are checked, the extraction is stored with review status "pending"
piclas-db literature add work/table13-c1.extraction.yaml

# 4. somebody compares the stored values with the paper and approves (or rejects) them
piclas-db literature review yoon-2008/table13-c1 --approve --reviewer "Name" --notes "39 rows checked"

piclas-db literature list
```

`extract` fills the CSV and the record ([extract.md](extract.md)). Only a few things are entered by hand: who extracted the data
(`--by`), what they are (`quantity.description` and the assignment in the record) and units that are not in the column header
(`--x-unit`, `--y-unit`).

**By hand** only where nothing can be read automatically: fit formulas (`literature template --formula`, see below) and data that
`extract` does not find (e.g. very small open symbols in a poor scan):

```bash
piclas-db literature template yoon-2008 ionization-h2plus --page "15 (927)" --table 13 -o work/
# enter the values exactly as printed in work/ionization-h2plus.csv, complete the record, then literature add as above
```

The values are stored as printed (e.g. in 10⁻¹⁷ cm²); the units in the record convert them to eV and m² when they are used. This
keeps the comparison with the paper simple and makes unit errors visible in the record instead of hiding them in the numbers.

## DOI and citation

`import --literature` finds the DOI and the citation itself; `--doi` and `--reference` are only needed where that fails or to
override it.

1. **DOI** from, in this order: the PDF metadata (document info, XMP), the text of the first two pages (journals print the
   article's own DOI there; the reference list comes later), the file name of the download (IOP `0953-4075_2F21_2F6_2F014`, APS
   `PhysRevA_6_1507`, AIAA `6_2007-4543` and `1_22095`, AIP `1_872535`, Academic Press `adnd_1997_0732`, URL-encoded DOIs).
2. **Check at Crossref**: a DOI is taken when Crossref knows it and its title is on the first pages of the PDF. This catches a
   download that contains another article than its name says (a wrong file from the publisher). Scans without text are not
   compared.
3. **Search**: without an accepted DOI, the first lines of the PDF (or the file name of a scan) are searched at Crossref. A hit is
   taken only if its **whole title is in the text, in order** (compared by letters and digits, so line breaks, hyphenation, accents
   and formula spacing do not matter; in titles of 20 or more letters and digits up to 5 % may differ, for the OCR text layers of old
   scans: `Ar+` read as `AI+`) and its **first author's family name** is on the page (with and without spelled-out
   umlauts). For a scan without text the file name is compared instead: 60 % of the title words and the author must be in it, and of
   several such hits the title that runs along the name wins. Of several fitting hits (versions of one paper, e.g. a journal article and its conference paper with the same title
   and author, or papers of a series with almost the same title), the one whose title differs in the fewest characters, then the
   one whose page range fits the page count of the PDF (a whole book against one of its chapters, an article against its
   conference version), then the one whose journal (also abbreviated, as old title pages print it) and year are on the page,
   otherwise the first. If no hit is
   taken, the paper's notes name the closest one with the share of its title found on the page (`10.1088/… (67 % of its title on
   the page) not taken`): if it is the paper after all, import it with `--doi`. Counting title words was not enough: a dissertation matched a chapter of its committee chair with a similar title, a
   report matched a chapter of its author whose title words were all on the page. For a scan without text, 60 % of the title words
   and the author must be in the file name.
4. **OpenAlex**: if Crossref has nothing, the title lines of the first page (up to the byline) are searched at OpenAlex
   (api.openalex.org), which also knows reports, theses and books without DOI; the same checks apply. A paper found there may
   have no DOI: it is stored with the citation. Without a key, all requests of one IP share a small daily budget (about 100);
   a free key from openalex.org/settings/api in `$OPENALEX_API_KEY` raises it. OpenAlex errors (unreachable, HTTP 429) appear
   in the paper's notes.
5. **Open Library**: if nothing else was found, Open Library (openlibrary.org, Internet Archive; free, no key) is searched for books
   without DOI, with the title lines of the first page or, for a scan without text, the words of the file name
   (`Park 1990 - Nonequilibrium Hypersonic Aerothermodynamics.djvu`); the same checks apply (Crossref and OpenAlex list such books
   only by their reviews, which fail the author check). The citation gets the ISBN (13 digits preferred); the year is the first
   edition's.
6. **Citation** from the Crossref, OpenAlex or Open Library record: authors (initials), title, journal volume(issue):pages, year (OpenAlex:
   first author's family name, title, year).

The import prints one block per paper with a mark (on a terminal in color: green ✓ fine, yellow ! to check, red ✗ failed,
= already in the store), the key, the DOI with where it was found and the link to check it, the citation and the reasons to check;
at the end a summary and the next steps as commands to copy (`-n`/`--dry-run` first is a good idea for many papers):

```
✓ author-2001          2001-Author-Rate-Parameters.pdf
      DOI   10.9999/test.2001.42 (first pages)   https://doi.org/10.9999/test.2001.42
      cite  A. Author, B. J. Other, Rate parameters for imaginary plasmas, J. Invent. Res. 12(3):100-110, 2001 (Crossref)
! other-1994           1994-Other-Book.pdf
      DOI   10.9999/book (Crossref search)   https://doi.org/10.9999/book
      check DOI found by searching Crossref for the first lines of the PDF: open the link and compare title and authors
✗ —                    1995-Laux-Direkte-Simulation.pdf
      DOI and citation not found: give --doi or --reference

3 paper(s): 1 fine, 1 to check, 1 failed (dry run: nothing copied)

Next steps
1. Check the 1 paper(s) marked ! (open the DOI link, compare title, authors and key). A wrong DOI or key: import that file alone, e.g.
    piclas-db import 1994-Other-Book.pdf --literature other-1994 --doi DOI
2. Import the 1 failed paper(s) one by one, with the DOI or the citation (books, theses and reports have no DOI):
    piclas-db import 1995-Laux-Direkte-Simulation.pdf --literature laux-1995 --doi DOI   # or --reference "AUTHORS, TITLE, ..., YEAR"
3. Import the 2 paper(s) found (move the ones you import alone out of the way first):
    piclas-db import 2001-Author-Rate-Parameters.pdf \
        1994-Other-Book.pdf \
        --literature
```

A paper is marked ! when its DOI was found by a search or in the file name only, Crossref could not be asked, it has no DOI, its
key got a suffix (`park-1993b`: another paper has that key), or a note applies (e.g. the title is not on the first pages).

**Overview, checklist and review.** Each block is numbered (`[7/18]`) and separated by a line; after the last block a table lists
every paper in one line (number, mark, key, DOI with where it was found or the reason of a failure, file). `--checklist FILE` writes
the same as a Markdown checklist with the DOI links, to tick off in an editor.

`--review` goes one step further: after the overview it walks through the papers still to decide, one at a time, and keeps the position
itself:

```
[7/18] ! bird-1994            1994-Bird-Molecular-Gas-Dynamics-….pdf
      DOI   10.1093/… (Crossref search)   https://doi.org/10.1093/…
      check DOI found by searching Crossref for the first lines of the PDF: open the link and compare title and authors
  [2/9] o open link, p pdf, y import, k key, d doi, r citation, s skip, q quit >
```

`o` opens the DOI link in the browser (for a paper without DOI a Google Scholar search for its file name), `p` opens the PDF, `y` imports the paper, `k KEY` changes the key, `d DOI` or `r TEXT` give the DOI or the citation
(looked up again), `s` skips, `q` stops. Decisions are remembered in `.piclas-db-review.yaml` of the current directory; the same
command later continues with the papers not decided yet (imported ones are `=`). `--review` needs a terminal.

`-n --review` (dry run) decides now and imports later: nothing is stored, `y` approves a paper with its key, DOI and citation (also
corrected ones), and the next `--review` without `-n` imports the approved papers first, without asking again, then continues with the
rest.

While the papers are looked up at Crossref, a bar with counter and spinner shows the progress on the terminal
(`⠋ [█████░░░░░░░░░░░░░░░] 4/18  22% 1995-Laux-….pdf: DOI and citation (Crossref)`); it is drawn on stderr and disappears when
the output is redirected.

Colors: `--color auto` (default: on a terminal), `--color always` (also through a pipe, e.g. `| tee import.txt` or `| less -R`),
`--color never`; the environment variables `NO_COLOR` (no colors) and `FORCE_COLOR` or `CLICOLOR_FORCE` (colors also into a pipe)
work too. `--color` is also an option of `diff`.

Offline (or with `--no-lookup`) the DOI from the PDF, or from a file name that allows only one DOI, is taken unchecked, without
citation from Crossref. The paper's record keeps where the DOI and the citation came from (`doi_found_in`, `reference_from`).
Books and old papers without DOI need `--reference` and a key (`--literature KEY`).

**The same paper in another file:** a cover page added or removed by the journal, a watermark with the download date, or another
download give another sha256. A new PDF is therefore also compared with the papers in the store: by its DOI (reliable), and for
papers without DOI by the text of the first 8 pages (word sequences compared with tolerance; at least 70 % of the shorter text must
be in the other; scans without text layer cannot be compared). A match is marked `≈` and not imported:

```
≈ laux-1995            laux-cut.pdf
      same paper as laux-1995 (81% of the text of the first 8 pages), other file: 11 instead of 12 pages
      not imported; to keep this file as another version: --literature laux-1995 --new-version
```

`--new-version` keeps the file as a further version under the paper's key (its own sha256; extraction records name the exact file,
so page numbers stay valid). A suffixed key (`park-1993b`) is only given to a different paper of the same first author and year.

**Book scans (DjVu):** papers and books can also be DjVu files (`.djvu`, as many book scans are). Their hidden text layer is read
with `djvutxt` and their page count with `djvused` (DjVuLibre: `sudo apt install djvulibre-bin`; without it a DjVu file counts as a
scan without text). They are stored with their extension (`park-1990_<sha8>.djvu`). `extract` reads PDFs only: a table of a book
scan is entered by hand from the page (`djview`, or one page converted with `ddjvu -format=pdf -page=326 book.djvu page.pdf`), see
tutorial T6, section 4.

**Key and file name:** `--literature` without a key takes the first author's family name and the year from Crossref (umlauts
spelled out, other accents dropped: Müller → `mueller-1990`, Gökçen → `goekcen-2007`), with `b`, `c`, ... if the key is taken. The paper is stored as `literature/<key>/<key>_<sha256[:8]>.pdf`
(papers imported before 0.44.0 keep their names `undated_<sha>.pdf`).

## Wanted papers

Papers that are needed but not yet in the store go on a wanted list, `literature/wanted.yaml` in the private store (it shows
which papers the store holds and lacks, so it is not part of the public repository):

```bash
piclas-db literature want author-1990 --reference "A. Author, A Book, Publisher, 1990" --needed-for "rate table p. 326"
piclas-db literature want other-1987 --reference "B. Other, J. Test 20:1, 1987" --doi 10.0000/other --note "publisher gave the wrong file"
piclas-db literature wanted        # the list, with doi.org links, what each paper is needed for and the notes
piclas-db literature unwant author-1990
```

`want` on an existing key updates the entry and adds the note. `piclas-db store` ends with `2 paper(s) wanted: …`. Importing a paper
whose key or DOI matches an entry removes it (`WANTED other-1987: no longer wanted`). In a store that is a git repository, every
change of the list is committed.

## Extraction record

| Section | Content |
| --- | --- |
| `created` | UTC time, piclas-db version and commit, who entered or extracted the data |
| `source` | paper in the store (key, sha256 of the PDF), DOI, citation, page (index and printed label), table or figure |
| `method` | `manual` (typed), `text` (copied from the text layer), `ocr`, `vector` or `raster` (digitized figure) |
| `columns` | units of energy and cross-section as printed, e.g. `eV`, `keV`; `1e-16 cm^2`, `10^-17 cm2`, `A^2`, `a0^2`, `pi a0^2` |
| `quantity` | what the data are and the suggested assignment (pair, kind, key) |
| `accuracy` | accuracy of the extraction (exact for typed values) and the uncertainty stated in the paper, kept apart |
| `environment` | Python, numpy and platform; extraction tools add their versions |
| `review` | `pending`, `approved` or `rejected`, reviewer, date, notes |

`literature add` refuses data with energies that do not increase (typical typing error), negative values, unknown units, a missing
page or table/figure, and a paper that is not in the store or whose sha256 differs. A review changes only the record, never the
values; in a private-repository store it is committed like every import.

## Energy frame

PICLas looks cross-sections up at the **collision (center-of-mass) energy** E = μg²/2: this is what the reservoir regression checks
of PICLas confirm (`piclas-db reservoir --regressioncheck`, H₂⁺ + H₂ agree within 1 % only with the collision energy; with the
laboratory energy they would differ by about 40 %). Many papers on heavy-particle collisions give the laboratory (ion impact)
energy, so the record says which one is meant:

```yaml
columns:
  energy: {unit: eV, frame: lab, mass_amu: 2.0159, target_mass_amu: 2.0159}    # E_cm = E_lab m_target / (m_projectile + m_target)
```

`frame: collision` (default for energies) uses the values as they are; `frame: lab` (default for velocities) needs both masses and
converts. Electron collisions are unaffected (m_e ≪ m_target).

## Reviewing an extraction

Builds use approved extractions only (or, with `--allow-unreviewed`, pending ones too). A review is done by someone who did not make
the extraction. piclas-db lists the steps, explained, for the kind of extraction (rate table read from the text layer or entered by
hand, raw copy, data series, fit formula):

```bash
piclas-db literature checklist farbar-2008/table2-rates-air                     # on the terminal
piclas-db literature checklist farbar-2008/table2-rates-air --markdown -o issue.md   # a GitLab issue body with check boxes
piclas-db literature checklist --pending --markdown -o issues/                  # one file per pending extraction
```

The steps: update the store (`piclas-db fetch`); check the extraction out into a working folder (`literature checkout PAPER/NAME
-o DIR`: the stored data and record, and the path of the paper; nothing in the store changes); read the decisions in the notes;
compare with the page (for rate tables row by row, with the double entry for tables entered by hand; for series and formulas the
labelled points, units, energy frame and assignment), with the dry run and its picture against a database; then
`literature review ... --approve` or `--reject` with notes, and `piclas-db push`. Each step has its check boxes; in an issue the
reviewer ticks them as they go.

## Fit formulas

Review papers often give fit formulas instead of tables (e.g. Janev et al. 2003). A formula extraction stores the expression as
printed, evaluated on a logarithmic grid when it is used:

```bash
piclas-db literature template janev-2003 h2plus-h2-cid --page 87 --equation 209 --formula -o work/
```

```yaml
# work/h2plus-h2-cid.formula.yaml (E in the unit of the record, sigma in its cross-section unit)
expression: 4.05 / E**0.653 * exp(-3.15 / (E - 2.0)**1.65) + 0.139 * E**0.318 * exp(-680 / E**2.10) / (1 + 2.75e-12 * E**2.65 + 9.04e-23 * E**4.65)
parameters: {}        # named parameters, e.g. from a coefficient table
threshold: 2.0        # zero at and below
range: [2.0, 1.0e5]   # validity range from the paper
points: 200
```

Only arithmetic (`+ - * / **`, also `^`), `exp`, `log`, `log10`, `sqrt`, `abs`, numbers, `E` and the parameters are allowed; the
expression is parsed, never executed as code. `literature add` evaluates it and refuses values that are not finite or negative in
the range (threshold or range missing).

### Parameters from a table

Many review papers give one formula and a table of parameters, one column per process (Janev et al. 2003: Eq. (14) and Table 3 for
ionization from 1s, 2s, 2p, n = 2, 3). `extract --table` stores such a table as a **parameter table** (no energy column, first column:
row labels), and a formula takes its parameters from one column:

```bash
piclas-db extract janev-2003 --page 130 --table 3 -o work/            # -> work/table3.extraction.yaml (parameter table)
piclas-db literature add work/table3.extraction.yaml
piclas-db literature template janev-2003 h-ion-1s --page 13 --equation 14 --formula --parameters-from janev-2003/table3 --column 1s -o work/
```

```yaml
# work/h-ion-1s.formula.yaml
expression: 1e-13 / (I * E) * (A0 * log(E / I) + A1 * (1 - I / E) + A2 * (1 - I / E)**2 + A3 * (1 - I / E)**3 + A4 * (1 - I / E)**4 + A5 * (1 - I / E)**5)
parameters_from:
  table: janev-2003/table3
  column: 1s                  # header text or number (1 = first value column)
  rows: {I: In (eV)}          # only where parameter name and row label differ (compared without spaces and case)
threshold: 13.6
range: [13.6, 1.0e5]
```

`literature add` reads the parameters from the stored table (every parameter of the expression must be found, otherwise the rows of
the table are listed) and freezes them into the record together with the sha256 of the table. One formula per column: for the
other states only `column` changes. Janev Eq. (14) with Table 3, 1s: maximum 6.2 × 10⁻¹⁷ cm² at 57 eV.

### Example: H₂⁺ + H₂ in SpeciesDatabase.h5

`SpeciesDatabase.h5` has `H2-H2Ion1/REACTION/H2Ion1-H2` and `H-H2-HIon1` from Janev et al. 2003, Eqs. (207) and (209). Evaluated
directly, both formulas reproduce the datasets exactly (ratio 1.000), but at the **laboratory** energy: the formulas use the ion
impact energy, while PICLas uses the collision energy, which is half of it for H₂⁺ + H₂. With `frame: lab`, the rebuilt datasets
differ from the database by +18 % (charge transfer) and −10 % (dissociation) in the median and up to a factor of two near the
thresholds: the database (and the regression checks built on the same data) evaluate these cross-sections at twice the intended
energy.

## Combining extractions

One cross-section can be put together from several extractions, each used in an energy range (collision energy in eV):

```yaml
literature:
  - parts:
      - {source: literature/yoon-2008/table12-c1, range: [16, 25]}     # total ionization (dissociative part < 1 % there)
      - {source: literature/yoon-2008/table13-c1, range: [30, 1000]}   # partial ionization H2+
    zero_at: 15.4             # optional: sigma = 0 at this energy (threshold) before the first point
    pair: H2-electron
    kind: REACTION
    key: H2Ion1-electron-electron
```

The ranges must not overlap; every part must have data in its range. `build` reports how well the two sources agree at every seam
(at the same energy where one source extends into the range of the other, otherwise against an extrapolation), so that a mismatch
between two sources does not go unnoticed. The dataset carries the citations of all parts, `* Parts` with the ranges,
`* Zero at` and the review of every part; `check` warns if one part is not reviewed.

**Why combine?** The reaction e + H₂ → H₂⁺ + 2e needs the *partial* cross-section for H₂⁺ (Yoon Table 13, column H₂⁺), not the
*total* ionization (Table 12 = H₂⁺ + H⁺, the H⁺ part is a reaction of its own). Table 13 starts at 30 eV; below 25 eV the paper
recommends the total cross-section and states that dissociative ionization contributes less than 1 % there, so total ≈ H₂⁺
(Sec. 9). Table 12 is used only where Table 13 has no values; at the seam both sources are compared at the same energy (30 eV:
−1.4 %, the H⁺ part).

### Seeing the parts

```bash
piclas-db build recipe.yaml -o database.h5 --plot-parts plots/     # while building: one plot per combined dataset
piclas-db plot database.h5 --parts                                    # a built file: parts from its provenance (* Parts)
piclas-db plot SpeciesDatabase.h5 --pair H2-electron --key H2Ion1-electron-electron \
    --explain literature/yoon-2008/table12-c1 literature/yoon-2008/table13-c1   # a file without provenance: parts from the numbers
```

The plots show every part in its colour and energy range, the complete data of each source (thin line, from the store), the seams
with the agreement of the sources there, and the zero point. `--explain` finds for every point of an existing dataset the source
with the same energy and value (float32 precision), prints the ranges and the recipe entry that rebuilds the dataset, and lists the
points that come from none of the sources. For `SpeciesDatabase.h5`: 16–25 eV from Table 12 (19 points), 30–1000 eV from Table 13
(39 points), and σ = 0 at 15.4 eV.

This reproduces `H2-electron/REACTION/H2Ion1-electron-electron` of `SpeciesDatabase.h5`: Yoon Table 12 (16–25 eV) and Table 13,
column H₂⁺ (30–1000 eV) give the same 58 values (to the float32 precision of the database); the database starts with σ = 0 at
**15.4 eV**, while the paper gives 15.426 eV as ionization potential.

## Reaction rate tables

Arrhenius parameters k = C T^n exp(−T_d/T_x) of a paper's reaction table are stored as a rate table: one CSV row per reaction and
third body, as printed, with a record that says the unit of C and which chemistry models of a database come from this paper.

```bash
piclas-db literature template author-2001 table2-rates-air --page "5 (389)" --table 2 --rates -o work/
# enter the rows in work/table2-rates-air.csv, set columns.rate.unit, quantity.assignment.chemistry_model (e.g. Author2001) and
# quantity.mixture (air)
piclas-db literature add work/table2-rates-air.extraction.yaml
```

Invented species and values:

```
row,reaction,third_body,C,n,Td,Tx
1,Tx2 + M -> Tx + Tx + M,"Tx, Qq",3.0e22,-1.6,100000,Ta
1,Tx2 + M -> Tx + Tx + M,molecules,7.0e21,-1.6,100000,Ta
2,Tx2 + Qq -> TxQq + Tx,,6.4e17,-1.0,38000,T
3,Tx + e- -> Tx+ + e- + e-,,3.9e33,-3.78,150000,Te
```

* **Species** as printed (N2+, NO+, C+6, e-); third bodies as M or A, with the species of the row in `third_body`: one species, a
  list, `molecules` or `atoms` (ions by their composition, as in DSMC where ions take the properties of their neutral), `others`
  or `all`. A species on both sides (N2 + Ar → N + N + Ar) is the third body too.
* **C** as printed (`3.0e22` or `3.0^22`) in `columns.rate.unit`: `cm^3/(mol s)`, `m^3/(molecule s)`, `cm^3/(molecule s)`,
  `cm^3/s`; the unit applies to the order of the reaction, so termolecular recombinations in such a table are in cm⁶/(mol² s).
  Converted to the PICLas prefactor (m³/s per molecule) when compared.
* **Tx**: T, Ta (√(T T_v)), Tv, Te, Tve, Ttr. T_d may be negative where the paper prints it so.
* `quantity.assignment.chemistry_model`: the suffix of the chemistry models in `AvailableChemistryModels` that cite this paper
  (`Author2001` for `Air_7Spec_9Reac_Author2001`).

Before storing, `literature add -n RECORD.yaml` checks the record and shows every row as understood (reaction, third bodies, C
converted to PICLas units, n, T_d, Tx); with `--compare DATABASE.h5` each row is also looked up among the database's reactions: `=`
the reactions with the same values, `≠` the closest one with its differences, `–` no such reaction (e.g. recombinations, which PICLas
computes from the forward rate). Nothing is stored. When the record names a chemistry model (`quantity.assignment.chemistry_model`), only the
reactions of that model are compared: a model that stores only the forward direction of an exchange reaction (Laux 1995) shows the
reverse rows of its paper as `– not in Laux1995 (in: Farbar2008)`, not as a difference with another paper's values. Without a
chemistry model (a paper no model cites directly, e.g. Park 2001), all models are compared: `=` then names the models that take the
paper's values (`= N2+C_CN+N#2 (Johnston2014, Park1994)`), and `≠` is gray, since another paper's reaction is expected to differ. Rows with a
third body are compared with the reaction the model uses for that third body: the explicit one (`N2 + e-`) or the `M` reaction
whose non-reactive species (per model, in `ChemistryModel`) include it, so that a row for O2 + N is not matched with O2 + e- that
happens to carry the same values. C appears twice: as in the paper (in the unit of the record, named in the column header, so that the value can be found on the page)
and converted to PICLas units (m^3/s per molecule, m^6/s for three-body reactions), which is what is compared. On a terminal, in a
row with `≠` the row's name (label, reaction, third body) is yellow, and each compared value (C, n, T_d) is
green where it matches the database and red where it differs, so only the differing values stand out; `=` is green, `–` gray
(`--color always|never`).

### Correcting a rate table by command

`extract --rates` lists what to check and prints the command for each correction; the same commands work for tables entered by hand.
They change the rate table and write the reason into the record's notes in one step, and they write only if the table stays
readable (a row they write that does not balance is flagged, not refused: a misprint may be kept as printed):

```bash
piclas-db literature row RECORD add "15F,O + NO+ -> O2 + N+,,1.66e-18,0.5,77200,T" --note 'row 15F: printed "77 2000", entered as 77200'
piclas-db literature row RECORD set 1E "reaction=N2 + e- -> N + N + e-" --note "row 1E: printed N + N + A (misprint)"
piclas-db literature row RECORD set 2 n=-0.5 Td=59500 --note "row 2: read again from the page"
piclas-db literature row RECORD keep R18 R19 --note "only R18 and R19 used"           # delete all other rows
piclas-db literature row RECORD delete 7 --note "row 7: radiative recombination, not an Arrhenius reaction"
piclas-db literature note RECORD "M taken as molecules, A as atoms (DSMC classes; the paper lists no species)"
```

**A reaction that does not balance** (elements or charge differ between the sides, e.g. Gökçen 2007 row 25 `CH3 + CH2 -> C2H2 + H`)
is flagged with three options, each with its command; decide on the page:

* a) **keep as printed** (`literature note`): the table stays as the paper prints it, the note records the decision; the usual
  choice when no model uses the reaction (`add -n --compare` shows `–`), best with the probable reading in the note
* b) **correct it** (`literature row ... set ROW "reaction=..."`): only with a reason (another source, an obvious misprint); the note
  keeps the printed form
* c) **leave it out** (`literature row ... delete ROW`): the row is deleted from the table; only if no chemistry model needs it.
  Check first: `literature add -n RECORD --compare <database.h5>` must show `–` (no such reaction in the database, or not in the
  record's model) in the last column of that row; a `=` or `≠` there means a model uses the reaction

**Fields of the record** (chemistry model, unit, mixture, method, and for series the assignment and energy frame) are set by command
as well:

```bash
piclas-db literature set RECORD chemistry_model=Park1994 "unit=cm^3/(mol s)" mixture=mars method=manual
piclas-db literature set RECORD pair=XeIon1-electron kind=REACTION key=XeIon2-electron-electron "unit=1e-16 cm^2"
```

`unit` is the unit of C for a rate table and of the cross section for a series; `frame` the energy frame of a series (`lab`,
`collision`); a laboratory frame needs the masses of projectile and target to give the collision energy PICLas uses
(`literature set RECORD frame=lab mass_amu=2.01533 target_mass_amu=2.01588`, H2+ on H2); `energy_unit` the unit of the energy.

**The picture of a dry run.** `literature add -n` also draws what it checked, next to the record as `<name>.check.pdf`:

* a series (or formula): σ(E) in PICLas units (eV, m²), log-log; with `--compare DATABASE.h5` the database's dataset of the same
  assignment (pair, kind, key) drawn wide and pale underneath. A misread value shows as a spike, a wrong unit as the whole curve
  shifted by a power of ten. The first point, the maximum, the last and a few in between are labelled with their row number and
  their values as printed, in the paper's units, to find them on the page
* a rate table: one page per reaction, k(T_x) for every third-body row from 1000 to 30000 K; with `--compare` the reaction the
  comparison found, dashed, and below the ratio database/paper, where differences invisible in k (T_d 59 360 against 59 400:
  4 % at 1000 K) show, labelled with the ratio at both ends

`RECORD` is the `.extraction.yaml` of the rate table. `add` takes a whole row in the table's order (`row,reaction,third_body,C,n,Td,Tx`;
quote it); a row added for a `# not converted` comment replaces that comment. `set` and `delete` act on every row with that label (a
third-body block of Park's tables shares one label), or with `ROW@SPECIES` on the row of one third body only (`set 1@O2 C=7.0^22`;
a row listing several species, `"N2, O2, NO"`, is split so that only O2 changes). The record keeps facts and decisions only; what `extract` asks you to check
stays in its output.

### Two ways to a rate table

**From the text layer** (most PDFs since about 2000): `piclas-db extract PAPER --page P --table T --rates MIXTURE` reads the table
and converts it ([extract.md](extract.md)); the output lists what to check (misprints, unbalanced reactions, how M and A were
read). You correct those rows, check, and store.

**By hand, with double entry** (scans, and text layers that cannot be read): two people (or one person and a second, independent
source) enter the same table, each from the page, without looking at the other's entry; `literature compare` then lists every row
where the two readings differ, and each difference is looked up on the page. Two independent readings that agree are far more
reliable than one reading checked by eye; this is the usual procedure for data typed from print. The second reading can also be a
table from another source (an earlier transcription, a colleague's file), but it must be made from the page, not copied from the
first.

```bash
piclas-db literature template park-1993 table2-rates-air --rates --page 5 --table 2 -o first/
piclas-db literature template park-1993 table2-rates-air --rates --page 5 --table 2 -o second/
# person 1 fills first/table2-rates-air.csv, person 2 fills second/table2-rates-air.csv, each from the page
piclas-db literature compare first/table2-rates-air.extraction.yaml second/table2-rates-air.extraction.yaml
```

```
✗ 125 row(s) agree, 2 difference(s)
  Look each one up on the page: one of the two readings is wrong there, or a decision (misprint) differs. Then:
    ✗ differs:            N2 + M -> N + N + M [O2]: C 7e+21 vs. 7e+22
        your reading is wrong: piclas-db literature row first/table2-rates-air.extraction.yaml set 1@O2 C=7e+22 --note "row 1: corrected after the double entry (C 7e+21 vs. 7e+22)"
        the second is wrong: piclas-db literature note first/table2-rates-air.extraction.yaml "second reading wrong in row 1 (C 7e+21 vs. 7e+22); the page shows the first"
    ! only in the second: NO + M -> O + O + M [N] (row 3)
        your reading missed it: piclas-db literature row first/table2-rates-air.extraction.yaml add "3,NO + M -> O + O + M,N,1.1e+17,0.0,75500,Ta" --note "row 3: added after the double entry"
        not on the page: piclas-db literature note first/table2-rates-air.extraction.yaml "second reading has a row 3 [N] that is not in the table"
  then compare again:
    piclas-db literature compare first/table2-rates-air.extraction.yaml second/table2-rates-air.extraction.yaml
```

`compare` takes two rate tables or their records, compares row by row per third body (`"N2, O2, NO"` in one row counts as three
rows, so grouping does not matter), names the reaction as written in the table, and reports differing units or chemistry models
of the records. Rows that differ only in how the reaction is written (a misprint corrected in one reading: Park 1993
`NO + M -> N + O + M` against the printed `NO + M -> O + O + M`, all values the same) are one item; once the first reading's notes
record the decision (naming the printed reaction and the entered products), they count as agreeing (`✓ decided (in the notes)`).
For every difference it prints the command for either outcome (red ✗ values differ, yellow ! a row in one reading
only): correct the first reading (`literature row`), or record that the second is wrong (`literature note`); when they agree, it
prints the note for the double entry and the next check. Exit code 0 if the readings agree, 1 otherwise. When they agree, one of them is stored (`literature add`), with
`method: manual` and a note on the double entry; the other can be kept outside the store.

Names: `<table>-rates-<mixture>` for a rate table (`table2-rates-air`, `table2-rates-titan`) and `<table>-raw` for the raw copy of
the table it was converted from (`extract --table --rates`, [extract.md](extract.md)). `literature list` shows the store's papers and extractions as one table, a line per entry:

```
┌─────────────────────────────┬──────┬─────────┬──────────────────────────────┬──────┬────────┬────────────┬─────────────────────┬──────────────────────────┐
│ Paper / extraction          │ Page │ Table   │ Kind                         │ Rows │ Method │ Review     │ DOI                 │ Citation                 │
├─────────────────────────────┼──────┼─────────┼──────────────────────────────┼──────┼────────┼────────────┼─────────────────────┼──────────────────────────┤
│ farbar-2008                 │      │         │ paper                        │      │        │            │ 10.2514/6.2008-4103 │ E. Farbar, I. Boyd, Sim… │
│   table2-rates-air@2e780dec │ 9    │ table 2 │ rate table (air), Farbar2008 │   47 │ text   │ ✓ approved │                     │                          │
│   table2-raw@50572ba3       │ 9    │ table 2 │ raw copy                     │   47 │ text   │ ! pending  │                     │                          │
│ park-1990                   │      │         │ book scan                    │      │        │            │                     │ C. Park, Nonequilibrium… │
└─────────────────────────────┴──────┴─────────┴──────────────────────────────┴──────┴────────┴────────────┴─────────────────────┴──────────────────────────┘
2 paper(s), 2 extraction(s): 1 approved, 1 pending, 0 rejected
```

The page is the PDF page, with the printed page in brackets where recorded; the kind says what an extraction holds (raw copy, rate
table with mixture and chemistry model, data series, parameter table, fit formula); the review status is colored (green approved,
yellow pending, red rejected). DOI and citation are separate columns; citations are cut to the terminal's width (the whole one: `piclas-db store` or the record).
`literature list KEY ...` shows only those papers; `literature list | grep pending` what still needs a review.

`rebuild --explain` compares every Arrhenius reaction of a database with all rate tables in the store ([rebuild.md](rebuild.md)).

## Species parameter tables

Values per species for PICLas species attributes, e.g. the VHS and VSS parameters of Bird 1994 (Tables A1–A3): one row per species
(PICLas names), one column per attribute. Columns: `dref` (unit in the record, e.g. `1e-10 m`), `Tref` (K), `omega` (PICLas's
exponent), `viscosity_index` (Bird's ω of μ ∝ T^ω; PICLas's omega = index − 0.5, converted when used), `alpha` (VSS, PICLas's
`alphaVSS`). Molecular constants of diatomic molecules (Huber & Herzberg 1979, ground state X): `omega_e` (ωe, cm⁻¹ →
`CharaTempVib` = ωe·hc/k), `B_e` (Be, cm⁻¹ → `CharaTempRot` = Be·hc/k), `D0` (D₀⁰, eV, also cm⁻¹ or kJ/mol → `Ediss_eV`); hc/k =
1.438777 cm K (CODATA 2018). Polyatomic molecules (CCCBDB): `vib_modes` (fundamentals in cm⁻¹ separated by spaces, `1534x2`
for a doubly degenerate mode → `CharaTempVib`), `rot_constants` (A B C in cm⁻¹, one B for a linear molecule → `CharaTempRot` and
`MomentOfInertia` = h/(8π²cB)). Heats of formation: `dfH_298` (kJ/mol at 298.15 K, ion convention as ATcT) or `dfH_298_electron`
(NIST-JANAF's thermal electron convention for ions, converted with −5/2 R·298.15 per charge) → `HeatOfFormation_K` = ΔfH/R.
Web pages saved as PDF (CCCBDB, NIST-JANAF; `piclas-db guide cccbdb`, `guide nist-janaf`) can be read by piclas-db: `literature
template ... --fill` writes the rows from the text of the pages and names its choices (degeneracies, the row taken of several) in
the notes; compare this reading with one by hand (`literature compare`). NIST CCCBDB is also a source piclas-db downloads itself:
`piclas-db fetch --need cccbdb/ch4` stores the page of experimental data of a species (ch2, ch3, ch4, co2, hcn, h3ion1); the
pages in the store are compared by `rebuild --explain` (table `cccbdb/experimental`) and used in recipes with
`species_parameters: - source: cccbdb/ch4`. This page gives the fundamentals in whole cm⁻¹ (the vibrations page, saved as PDF and
read with `--fill`, one decimal more). NIST-JANAF tables likewise: `piclas-db fetch --need nist-janaf/fe-008` (tab-delimited text;
table `nist-janaf/tables` in `rebuild --explain`; `species_parameters: - source: nist-janaf/fe-008`). A value that holds for every row (the reference temperature of the table) is a constant of the record.

```bash
piclas-db literature template bird-1994 tablea2-vhs --species-parameters dref --constant Tref=273 --page "430 (409)" --table A2 -o bird-1994
# enter the rows: row,species,dref   e.g.  N2,N2,4.17
piclas-db literature add -n bird-1994/tablea2-vhs.extraction.yaml
piclas-db literature add bird-1994/tablea2-vhs.extraction.yaml
```

`rebuild --explain` compares every species attribute of a database with all species tables in the store (`/Species`: ✓ match within
0.5 %, ✗ differs with the value of the table; [rebuild.md](rebuild.md)). A recipe takes them with:

```yaml
species_parameters:
  - source: literature/bird-1994/tablea2-vhs
    attributes: [dref, Tref]      # optional: only these (column or PICLas name: alpha or alphaVSS, omega_e or CharaTempVib)
    species: [N2, O2, Ar]         # optional: only these rows
```

Later entries overwrite earlier ones; every value is named in the species' reference (`dref, Tref: <citation>, Table A2, row N2`).

## Use in recipes

```yaml
literature:
  - source: literature/yoon-2008/ionization-h2plus   # [@sha256] pins one version
    pair: H2-electron
    kind: REACTION
    key: H2Ion1-electron-electron                     # products (REACTION) or threshold: <eV> (ELECTRONIC, VIBRATION, ROTATION)
```

`build` uses only approved extractions; `--allow-unreviewed` also accepts pending ones (never rejected ones), and `check` then
reports them (`literature-unreviewed`). Each dataset carries the citation with DOI, table and page (`Reference`), the description
(`Info`), the stored file with its sha256 (`* Source`), the extraction (`* Extraction`) and the review (`* Review`).

## Example: H2 ionization in SpeciesDatabase.h5

`SpeciesDatabase.h5` cites Yoon et al. 2008 for `H2-electron/REACTION/H2Ion1-electron-electron`. Entered from Table 13 (column H2⁺,
30–1000 eV), `piclas-db diff` finds the same cross-section on a different energy grid: the database dataset is Table 13 above
30 eV plus 20 points below 30 eV, which correspond to the total ionization of Table 12 (the paper states that dissociative ionization
is below 1 % there). Rebuilding it completely needs both parts; recipes that combine several extractions into one dataset follow.

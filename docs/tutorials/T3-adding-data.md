# T3 Adding data

How original data get into the store. Prerequisite: [T1](T1-getting-started.md) steps 1 and 2 (installation, identity).

## The rule: originals only

The store keeps the files exactly as downloaded (byte for byte), each with a `meta.yaml`: provider, dataset, species, retrieval date,
sha256, who imported it and with which piclas-db version. Databases are always built from these originals, never from copies, so
every value in a `database.h5` can be traced to its source.

## Who you are

```bash
piclas-db config --set user.name "Ada Lovelace"
piclas-db config --set user.email ada@example.org
```

This name is stored as `imported_by` with every import, as `created.by` in extraction records and as reviewer of reviews. In a store
that is a clone of the private repository (T4), it is also the author of the commits. Instead of the configuration file,
`$PICLAS_DB_USER_NAME` and `$PICLAS_DB_USER_EMAIL` can be set (e.g. in scripts or CI).

## Downloads with instructions

```bash
piclas-db guide lxcat/phelps/n2               # LXCat: database(s)/species
piclas-db guide nist-asd/levels/arion1        # NIST ASD: energy levels of Ar II
piclas-db guide --recipe recipes/gec-argon.yaml   # everything a recipe needs that is not in the store yet
```

Every guide also states the terms of the provider (LXCat and NIST data must not be redistributed).

## Import

```bash
piclas-db import --source-dir ~/Downloads                  # all recognized files; others are skipped
piclas-db import Ar_II_levels.csv --species ArIon1         # NIST levels without the spectrum in file name or content
piclas-db import own-data.csv --custom my-measurement --retrieved 2026-11-01   # anything else, under custom/
piclas-db import --source-dir ~/Downloads --dry-run        # only show what would happen
piclas-db import --source-dir ~/Downloads/lxcat -n --compare SpeciesDatabase.h5   # and draw the LXCat cross-sections
```

With `--dry-run`, every LXCat download is also drawn: `<file>.check.pdf` in the current directory, first one overview page
with all cross-sections of the download (legend in parts per database and collision pair) (numbered, a symbol per process and a color per kind, the database's datasets wide and
pale underneath), then one page per cross-section (titled with its number) as
PICLas would store it (pair / kind / key), first, maximum and last point labelled; with `--compare` the dataset of the same pair,
kind and key in that database wide and pale underneath, and pages without one titled "(not in the database)".

Every LXCat process of a new file is also compared with the store: a file with nothing new is not stored, the same process
with other numbers is refused; `piclas-db store --check` finds files already in the store whose processes are all in other files
(`store --remove` removes them). Design: [duplicate-data.md](../design/duplicate-data.md).

`import` first lists all files it considers, with what each one is. LXCat files with the same data are imported once (the ZIP,
then a file named with its date, then TXT before XML), the others are marked as ignored; the pictures of `-n` are drawn after all
files were checked, and only when none failed. LXCat's `Download.zip` is imported as it is (TXT and XML inside are read and checked against each other; the store names the
file by database and species); an unpacked copy of it in the same folder is skipped. A file without a retrieval date in its content (text copied from the browser when LXCat's zip download fails) takes the date from
its name, e.g. `lxcat-phelps-e-co2-2026-12-02.txt` (the name `piclas-db guide` proposes); otherwise give `--retrieved`.

| File | Recognized by | Stored as |
|---|---|---|
| LXCat cross-sections (TXT) | `DATABASE:` and `SPECIES:`/`PROCESS:` lines | `lxcat/<databases>/<species>/` |
| LXCat cross-sections (XML) | `<lxcat>` root element | as TXT |
| LXCat download as ZIP (TXT + XML) | both inside are read and must agree process by process | as TXT, the ZIP is stored |
| LXCat swarm data | `DATABASE:` and `E/N` | `lxcat/<databases>/swarm/` |
| NIST ASD levels (CSV, tab, text) | columns `J` and `Level (cm-1, eV, Ry)` | `nist-asd/levels/<species>/` |
| Papers (PDF) | `--literature KEY --doi ...` | `literature/<key>/` |
| Anything else | `--custom NAME` | `custom/<name>/` |

A file that is already in the store (same sha256) is not imported again. A new download of the same dataset is stored next to the
old one; recipes use the newest, or a pinned one (`source: lxcat/phelps/n2@<sha256 prefix>`).

## Downloads that grow

LXCat lets you select processes. If you first download *Elastic* and *Excitation* and later *Ionization* of the same database and
species, import both: `import` says what the new file adds (`1 new process(es), 0 with a newer or other update time, 2 already in
the store`). A recipe then takes the processes of all downloads:

```yaml
cross_sections:
  - source: lxcat                      # all LXCat downloads in the store
    database: Biagi-v7.1
    species: e / Ar
    processes: [Elastic, Excitation, Ionization]   # optional: these must be there
```

The same process in several downloads is taken once; a newer update time replaces an older one (reported); the same process with
the same update time but other numbers stops the build (pin a file with `source: lxcat/<dataset>@<sha256>` instead). Downloads with
several databases (Biagi + Phelps in one file) are split by database, as every process keeps its `DATABASE`.

## Look at the store

```bash
piclas-db store              # list
piclas-db store --verify     # every file still matches its sha256?
```

## Papers

```bash
piclas-db import Yoon2008.pdf --literature yoon-2008 --doi 10.1063/1.2838023 \
    --reference "J.-S. Yoon et al., J. Phys. Chem. Ref. Data 37, 913 (2008)"
piclas-db extract yoon-2008 --page 15 --table 13 -o work/
piclas-db literature add work/table13-c1.extraction.yaml
piclas-db literature review yoon-2008/table13-c1 --approve        # reviewer: you
```

Details: [literature.md](../literature.md), [extract.md](../extract.md).

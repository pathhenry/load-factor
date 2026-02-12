---
name: taoyuan-loadfactor-report
description: Generate complete Taiwan airport monthly load-factor reports from CAA/MOTC Table 36 family PDFs. Outputs include nationwide totals, per-airport full details, full destination+airline tables (not top/bottom only), and rich HTML+PDF reports with CSV exports while preventing double counting.
---

# Taiwan Airport Loadfactor Report

Use this skill to produce a repeatable, data-backed report from a monthly CAA PDF.

## Scope

- Parse `表36` (all airports) and `表36-x` (individual airports) from the input PDF.
- Build two layers in one run:
  - all-airports nationwide dataset
  - per-airport full dataset
- Analyze complete data (full list), including:
  - destination
  - airline
  - full-service vs low-cost vs other
  - region
  - haul class (short/medium/long)
  - inbound vs outbound gap
  - route concentration (HHI)
- Include grouped route/airline detailed tables (for example: Japan, Korea, China/HK/MO, Southeast Asia, North America, Europe, Middle East, Oceania/Pacific).
- Generate both HTML and PDF reports, plus CSV outputs.

## Requirements

- `python3`
- `pdftotext` command available in shell
- Google Chrome or Chromium available for PDF rendering (HTML->PDF)

## Run

Run from the skill directory or use absolute script path:

```bash
python3 scripts/generate_report.py --pdf "<PDF_PATH>" --run-dir "<RUN_DIR>"
```

Example:

```bash
python3 scripts/generate_report.py \
  --pdf "/Users/henry/Downloads/114年12月_1752_091432.pdf" \
  --run-dir "/Users/henry/Documents/New project/taoyuan-loadfactor-2025-12"
```

HTML-only run:

```bash
python3 scripts/generate_report.py \
  --pdf "/Users/henry/Downloads/114年12月_1752_091432.pdf" \
  --run-dir "/Users/henry/Documents/New project/taoyuan-loadfactor-2025-12" \
  --no-pdf
```

Use custom classification overrides:

```bash
python3 scripts/generate_report.py \
  --pdf "<PDF_PATH>" \
  --run-dir "<RUN_DIR>" \
  --classification-file "/Users/henry/.codex/skills/taoyuan-loadfactor-report/config/classification_overrides.json"
```

## Output

Expect:

- `<RUN_DIR>/output/report_airports_<yyyy-mm>_loadfactor.html`
- `<RUN_DIR>/output/report_airports_<yyyy-mm>_loadfactor.pdf` (unless `--no-pdf`)
- `<RUN_DIR>/output/report_airports_<yyyy-mm>_formal.html`
- `<RUN_DIR>/output/report_airports_<yyyy-mm>_formal.pdf` (unless `--no-pdf`)
- `<RUN_DIR>/output/all_sections_destinations_<yyyy-mm>.csv`
- `<RUN_DIR>/output/all_sections_airline_routes_<yyyy-mm>.csv`
- `<RUN_DIR>/output/airport_totals_<yyyy-mm>.csv`
- `<RUN_DIR>/output/airport_route_airline_detail_<yyyy-mm>.csv`
- `<RUN_DIR>/figures/*.svg`
- `<RUN_DIR>/work/raw.txt` (intermediate text extraction)

## Counting Rule (Critical)

Prevent duplicate counting:

- Nationwide totals must come only from `表36 / 總計`.
- Per-airport totals must come only from each `表36-x / 總計`.
- Do not sum destination summary rows and airline detail rows together.

## Report Modes

- `loadfactor` mode: full-detail report (complete tables/charts) with HTML tabs + table sorting.
- `formal` mode: formal chapter-style narrative report.
- PDF output should include both versions in one run.

## Classification Rule (Critical)

- `airline_type`, `destination_region`, and destination route-group can be overridden by:
  - `/Users/henry/.codex/skills/taoyuan-loadfactor-report/config/classification_overrides.json`
- Default behavior is `--unknown-policy fail`:
  - when unknown airline/destination is found, the run stops
  - a pending file is written to `<RUN_DIR>/output/unknown_classifications_<yyyy-mm>.json`
- Required agent behavior:
  - ask the user to classify unknown items
  - update `classification_overrides.json`
  - rerun the report

Example override file keys:
- `airline_type`
- `destination_region`
- `route_group_by_destination`

## Failure Handling

- If `pdftotext` is missing, ask to install poppler and stop.
- If the PDF lacks `表36` family tables, ask for a compatible CAA monthly loadfactor PDF.
- If PDF rendering fails in restricted sandbox, generate HTML and CSV first, then rerun with permission for Chrome headless to output PDF.

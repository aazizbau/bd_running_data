# BD Running Data

Collect race editions in Bangladesh and summarize their distribution by year, host city, and advertised distance. The initial dataset covers selected marathons and road races in Dhaka and Chattogram. Each event record includes links to its sources.

## Run the pipeline

Install Python 3.10 or later and run these PowerShell commands from the repository root to create and use the virtual environment. The pipeline uses the Python standard library.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m bd_running_data
```

The default run uses three historical seed records and works offline. With an internet connection, import past and forthcoming editions from the configured [AIMS race pages](https://aims-worldrunning.org/directory.html):

```powershell
.\.venv\Scripts\python.exe -m bd_running_data --live
```

The live run saves the downloaded HTML to `data/raw/`. To repeat the extraction from those snapshots, use `.\.venv\Scripts\python.exe -m bd_running_data --from-html data/raw`.

## Export Dhaka International Marathon 2026 results

From the repository root, activate the virtual environment and run the results exporter in PowerShell.

```powershell
. .\.venv\Scripts\Activate.ps1
python -m bd_running_data.dhaka_marathon_2026
```

If PowerShell blocks activation scripts, run `.\.venv\Scripts\python.exe -m bd_running_data.dhaka_marathon_2026` directly.

The exporter writes `data/processed/dhaka_international_marathon_2026_results.csv` with the published standings for Marathon, Half Marathon, 10K General, and 10K Veteran. It adds the bib and the chip time and pace (`min/km`) for each recorded checkpoint and the finish. Checkpoint chip times are cumulative from the start. The `chip_time` column comes from the race standings. The `finish_chip_time` column comes from the runner's split table. Blank split cells mean the checkpoint did not apply to that category or the timing provider did not publish a reading for that runner.

The first run downloads missing standings snapshots to `data/raw/dhaka-2026-*.json` and missing runner details to `data/raw/dhaka-2026-runners/`. The first split download can take several minutes because the provider serves one response per bib. Rerun the same command after an interruption to continue from the saved responses. Subsequent runs can reproduce the CSV offline once the cache is complete.

Run `python -m bd_running_data.dhaka_marathon_2026 --refresh` to download current standings and rebuild the CSV using the runner-detail cache. To download all details again, supply a new `--raw-dir`. Use `--output` to save that refresh as a separate CSV.

## Export AIBA Sylhet National Marathon results

From the repository root, run this command in the activated virtual environment.

```powershell
python -m bd_running_data.aiba_sylhet_marathon_2026
```

The exporter writes `data/processed/aiba_sylhet_national_marathon_2026_results.csv` in the same format as the Dhaka CSV. It includes the 21.1K, 10K, 10K (Students), and 1K standings from the [RBAN timing page](https://rbantimingsolutions.com/results/95674) for the 13 November 2026 event. Raw JSON is saved to `data/raw/aiba-sylhet-2026-*.json`. The exporter reuses those snapshots on subsequent runs. Add `--refresh` to fetch new standings.

## Project layout

| Path | Purpose |
| --- | --- |
| `bd_running_data/` | AIMS extraction, dataset generation, and analysis |
| `config/sources.json` | AIMS race URLs, stable series IDs, and city labels |
| `data/seed/events.json` | Sourced historical records and manually verified distance details |
| `data/raw/` | Downloaded source HTML and race standings JSON, generated locally |
| `data/processed/events.json` | Consolidated edition records, generated locally |
| `reports/summary.md` | Counts by year, city, and distance, generated locally |

## Add events and interpret counts

To import another AIMS race, add its race page URL, host city or area, and a unique `series` ID to `config/sources.json`. Keep the ID stable if the sponsor or display name changes. For organizer pages or confirmed details missing from AIMS, add a sourced record to `data/seed/events.json` using the existing fields. Use `YYYY-MM-DD` for the local race date and numbers in kilometers for verified advertised distances. Use `[]` when distance data is unavailable.

The pipeline combines records with the same series ID and date, preserving the curated name and distances when a seed record matches an imported edition. An edition can count once in several distance categories. The distance counts reflect the categories recorded so far. The live report includes forthcoming dates published by AIMS, which may change.

## Publish the first commit

After creating the local commit on `main` and connecting `origin` to [the GitHub repository](https://github.com/aazizbau/bd_running_data), publish it with `git push -u origin main`.

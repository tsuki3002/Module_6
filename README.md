# Module 6: Data & GenAI Pipeline Management (Catalogue Pipeline)

This is my take-home task for Module 6 of the GenAI Intern Training 2026.

## Objectives of the module

Module 6 is about the data that sits behind the context of a GenAI app. The class example was a ShopCo support assistant that gave a wrong refund answer even though the prompt and the model were fine. The problem was in the pipelines: order status came from an old nightly copy, and the help-docs sync had been failing quietly for a week.

What the module teaches:
- Keep ingestion (offline) and serving (online) separate.
- Decide what goes into a knowledge base and what should be looked up live.
- Transactional pipelines vs knowledge pipelines.
- Pipeline definition (owner, source, schema, destination, cadence, SLA, failure policy), channels and runs.
- Batch, micro-batch, streaming and event-driven ingestion.
- Full refresh vs incremental sync, change detection (hash, timestamp, ID comparison), freshness windows.
- Parse, validate, normalise, deduplicate, enrich and lineage.
- Retries, idempotency, dead-letter, replay and backfill.
- Data quality checks (missing fields, schema drift, stale records, duplicates, bad references, outliers).
- Observability (last sync, counts, failures, freshness, index version) and when to re-index or re-embed.

The main points: process only what changed, make every step safe to run twice, put bad records aside with a reason, and watch freshness and not only errors.

## The task

Build a pipeline for ShopCo's product catalogue. The merchandising team exports a CSV every night. Descriptions and return rules go into the product index (knowledge). Price and stock must NOT go into the index because the assistant looks them up live.

The task had four parts: a design sheet, working out the 7 Dec results by hand, writing `ingest(csv_path, index_path)` in Python, and answering six questions.

## What I did

1. Wrote the design sheet for the catalogue pipeline (in `submission.md`, section 1).
2. Worked out the expected status of every row of the 7 Dec file by hand before coding (section 2).
3. Wrote `ingest.py`. For each row it trims the values, checks the rules, handles duplicate and conflicting SKUs, compares the five stored fields with the index to get the status (new / changed / unchanged / duplicate / rejected), and deletes products that are no longer in the file. It only saves the index at the end, so a failed run leaves the index as it was.
4. Ran it on the three files and compared the output with my hand table.
5. Answered the six questions (section 5).

## Result

| Run | Result |
|---|---|
| 6 Dec | 10 new, 1 rejected (TW-0001, category "Bath") |
| 7 Dec | 2 new, 2 changed, 5 unchanged, 1 duplicate, 5 rejected, 1 deleted (LP-3300) |
| 7 Dec again | nothing new, changed or deleted (safe to run twice) |
| 8 Dec | run failed: `missing column: description`, index not touched |

The 7 Dec output matches my hand-worked table.

## Files

| File | What it is |
|---|---|
| `ingest.py` | the ingestion function and the script that runs the 4 runs |
| `catalogue_2026-12-06.csv`, `-07.csv`, `-08.csv` | the nightly catalogue files |
| `product_index.json` | the product index created by the runs |
| `run_output.txt` | saved output of `python ingest.py` |
| `submission.md` | design sheet, 7 Dec table, output and answers to the questions |
| `requirements.txt` | no packages needed (standard library only) |

## How to run

You need Python 3.7 or newer. There is nothing to install, because only the standard library is used. A virtual environment is optional, but here is how to use one.

**Windows (PowerShell):**
```powershell
cd path\to\module_6
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
python ingest.py
```
If PowerShell blocks the activate script, run this first: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`

**Linux / macOS:**
```bash
cd path/to/module_6
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 ingest.py
```

To save the output in a file: `python ingest.py > run_output.txt`

To leave the virtual environment: `deactivate`

Notes:
- Run the command from the folder that has the CSV files.
- `python ingest.py` deletes `product_index.json` first and then runs 6 Dec, 7 Dec, 7 Dec again and 8 Dec, printing a JSON report for each run.
- To use the function on its own:
  ```python
  from ingest import ingest
  report = ingest("catalogue_2026-12-06.csv", "product_index.json")
  print(report["counts"])
  ```

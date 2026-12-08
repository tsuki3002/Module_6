# Module 6 Task: Catalogue Pipeline

Files: `ingest.py`, `run_output.txt` (output of the 4 runs), `product_index.json` (index after the runs), and the 3 catalogue CSVs.

---

## 1. Design sheet (product-catalogue pipeline)

| Field | My answer |
|---|---|
| Owner | Content: Merchandising team (they make the export and own the category list). Pipeline: AI platform team. Both should be told if it breaks. |
| Source | Nightly CSV export from the merchandising tool at 01:00. The category list (Audio, Bags, Footwear, Home, Kitchen) is master data from Merchandising. |
| Schema | 9 columns come in: sku, name, category, description, returnable, return_window_days, price_inr, stock, updated_at. <br>**Into the product index:** name, category, description, returnable, return_window_days (key is sku) plus a hash of these 5 fields. <br>**Not into the index:** price_inr and stock. They change every minute and must be exact, so the assistant gets them live from the pricing and stock services. updated_at is also not stored in the index. I only use it in the run log to see how fresh the file is. |
| Destination(s) | 1) product index (knowledge base / RAG). 2) a quarantine (dead-letter) table with the reason for each rejected row. 3) run reports / audit log (counts also go to analytics). Price and stock are not a destination of this pipeline. |
| Cadence | Batch, every night at 01:30 (after the 01:00 export). Whole file each time, but only changed products are updated (checked with the hash). Deleted products are found by comparing the SKU list. Batch is the slowest mode that still meets the target, so it is the simplest. A manual "run now" is possible and safe because running twice gives the same result. |
| SLA / freshness | A change in description or return rules is in the index within 24 hours of the export, never more than 24 hours behind. Alert if there is no successful run in 24 hours. Price and stock are not covered by this SLA because they are read live. |
| Failure policy | **Retry (temporary problems):** file not there yet, file storage timeout, index write failed. Retry with backoff (1, 2, 4 min) and keep checking for the file until 03:00. <br>**Stop the whole run:** missing/renamed column (schema drift), file unreadable or empty, or a suspicious drop in number of products (see Q5). Index is not touched, the last good index keeps serving, a person is alerted. Retrying will not fix a changed format. <br>**Put aside with a reason (row level):** unknown category, empty sku/name/description, bad returnable value, bad return window, conflicting duplicate SKUs. The other rows still go through and the index keeps the old version of a rejected SKU. Identical duplicates are just skipped. |
| Observability | **Dashboard fields:** last successful run, file name, rows read, count for each status (new / changed / unchanged / duplicate / rejected / deleted), quarantine count with reasons, number of products in index, index version, freshness (time since last good run). <br>**Alerts:** run failed or no success in 24 h -> AI platform on-call (and Merchandising if it is a column problem). Any rejected rows -> ticket to Merchandising for next working day with SKU, field and reason. Rejected rows more than 5% of the file or deletions more than 20% of the index -> page the pipeline owner. Run "succeeded" but 0 rows processed -> alert (this is a quiet failure). |

Note: the volume guard and alerts would be in the scheduler around `ingest()`. The function itself follows the rules in the task (a SKU missing from a valid file is deleted).

---

## 2. 7 Dec results by hand (done before coding)

After 6 Dec the index has 10 products. TW-0001 was rejected on 6 Dec because the category was "Bath", so it is NOT in the index.

| Row | SKU | Status | Why |
|---|---|---|---|
| 2 | HP-4710 | changed | return window 10 -> 7 |
| 3 | SH-4521 | unchanged | only updated_at changed (just re-saved) |
| 4 | KT-4588 | unchanged | only price and stock changed, not stored |
| 5 | EB-1001 | unchanged | "No " becomes "no" after trimming, window 0, same as index |
| 6 | BL-2203 | changed | description now has "and a 2-year warranty" |
| 7 | BP-5100 | rejected | window 45 is more than 30, index keeps 15 |
| 8 | SL-0907 | unchanged | only stock changed (0) |
| 9 | CR-6100 | unchanged | first copy, same as index |
| 10 | CR-6100 | duplicate | exactly same as row 9 |
| 11 | SP-8000 | rejected | rows 11 and 12 are different (description, price, updated_at) = conflicting |
| 12 | SP-8000 | rejected | same reason, both copies rejected, index keeps old |
| 13 | TW-0001 | new | category is now Home (valid), and it was never in the index |
| 14 | MT-7700 | rejected | "Fitness" is not one of the 5 categories |
| 15 | KN-2400 | rejected | description is empty |
| 16 | AF-9100 | new | valid, not in index yet |

**Deleted:** LP-3300 (in the index but not anywhere in the 7 Dec file). BP-5100 and SP-8000 are not deleted because their SKUs are in the file, only the rows were rejected.

**Counts:** new 2, changed 2, unchanged 5, duplicate 1, rejected 5, deleted 1.

**Compared with my code:** same, no differences. Running 7 Dec a second time gives no new / changed / deleted.

**8 Dec:** column `description` is renamed to `product_description`, so the run fails with "missing column: description" and the index is not touched.

---

## 3. Code

`ingest.py` in this folder. Short notes on how it works:
- It reads the whole file and checks the header first. If a column is missing it returns a failed report right away.
- It builds the new index in memory and only writes the file at the end (through a temp file and `os.replace`), so a failed run cannot leave a broken index.
- Duplicates are found by grouping rows by SKU. If all copies are the same, the later ones are `duplicate`. If they differ, all are `rejected`.
- Changed / unchanged is decided by comparing the 5 stored fields with the old index entry, so price, stock and updated_at do not matter.
- Deleted = SKUs in the old index that are not anywhere in the file (a rejected row still counts as being in the file).
- Nothing is hard coded to the given files.

I also tried some messy rows of my own (extra spaces, capital letters, "07", negative window, "maybe" for returnable, empty sku, short row) and they were handled correctly.

---

## 4. Output of `python ingest.py`

Summary: 6 Dec = 10 new + 1 rejected. 7 Dec = 2 new, 2 changed, 5 unchanged, 1 duplicate, 5 rejected, 1 deleted. 7 Dec again = nothing new, changed or deleted. 8 Dec = failed (missing column: description).

```json
{
  "file": "catalogue_2026-12-06.csv",
  "status": "success",
  "error": null,
  "rows": [
    {
      "row": 2,
      "sku": "HP-4710",
      "status": "new",
      "reason": ""
    },
    {
      "row": 3,
      "sku": "SH-4521",
      "status": "new",
      "reason": ""
    },
    {
      "row": 4,
      "sku": "KT-4588",
      "status": "new",
      "reason": ""
    },
    {
      "row": 5,
      "sku": "EB-1001",
      "status": "new",
      "reason": ""
    },
    {
      "row": 6,
      "sku": "BL-2203",
      "status": "new",
      "reason": ""
    },
    {
      "row": 7,
      "sku": "LP-3300",
      "status": "new",
      "reason": ""
    },
    {
      "row": 8,
      "sku": "BP-5100",
      "status": "new",
      "reason": ""
    },
    {
      "row": 9,
      "sku": "SL-0907",
      "status": "new",
      "reason": ""
    },
    {
      "row": 10,
      "sku": "CR-6100",
      "status": "new",
      "reason": ""
    },
    {
      "row": 11,
      "sku": "SP-8000",
      "status": "new",
      "reason": ""
    },
    {
      "row": 12,
      "sku": "TW-0001",
      "status": "rejected",
      "reason": "unknown category: Bath"
    }
  ],
  "deleted": [],
  "counts": {
    "new": 10,
    "changed": 0,
    "unchanged": 0,
    "duplicate": 0,
    "rejected": 1,
    "deleted": 0
  }
}
{
  "file": "catalogue_2026-12-07.csv",
  "status": "success",
  "error": null,
  "rows": [
    {
      "row": 2,
      "sku": "HP-4710",
      "status": "changed",
      "reason": ""
    },
    {
      "row": 3,
      "sku": "SH-4521",
      "status": "unchanged",
      "reason": ""
    },
    {
      "row": 4,
      "sku": "KT-4588",
      "status": "unchanged",
      "reason": ""
    },
    {
      "row": 5,
      "sku": "EB-1001",
      "status": "unchanged",
      "reason": ""
    },
    {
      "row": 6,
      "sku": "BL-2203",
      "status": "changed",
      "reason": ""
    },
    {
      "row": 7,
      "sku": "BP-5100",
      "status": "rejected",
      "reason": "return_window_days is more than 30: 45"
    },
    {
      "row": 8,
      "sku": "SL-0907",
      "status": "unchanged",
      "reason": ""
    },
    {
      "row": 9,
      "sku": "CR-6100",
      "status": "unchanged",
      "reason": ""
    },
    {
      "row": 10,
      "sku": "CR-6100",
      "status": "duplicate",
      "reason": "same as row 9"
    },
    {
      "row": 11,
      "sku": "SP-8000",
      "status": "rejected",
      "reason": "conflicting rows for SP-8000"
    },
    {
      "row": 12,
      "sku": "SP-8000",
      "status": "rejected",
      "reason": "conflicting rows for SP-8000"
    },
    {
      "row": 13,
      "sku": "TW-0001",
      "status": "new",
      "reason": ""
    },
    {
      "row": 14,
      "sku": "MT-7700",
      "status": "rejected",
      "reason": "unknown category: Fitness"
    },
    {
      "row": 15,
      "sku": "KN-2400",
      "status": "rejected",
      "reason": "description is empty"
    },
    {
      "row": 16,
      "sku": "AF-9100",
      "status": "new",
      "reason": ""
    }
  ],
  "deleted": [
    "LP-3300"
  ],
  "counts": {
    "new": 2,
    "changed": 2,
    "unchanged": 5,
    "duplicate": 1,
    "rejected": 5,
    "deleted": 1
  }
}
{
  "file": "catalogue_2026-12-07.csv",
  "status": "success",
  "error": null,
  "rows": [
    {
      "row": 2,
      "sku": "HP-4710",
      "status": "unchanged",
      "reason": ""
    },
    {
      "row": 3,
      "sku": "SH-4521",
      "status": "unchanged",
      "reason": ""
    },
    {
      "row": 4,
      "sku": "KT-4588",
      "status": "unchanged",
      "reason": ""
    },
    {
      "row": 5,
      "sku": "EB-1001",
      "status": "unchanged",
      "reason": ""
    },
    {
      "row": 6,
      "sku": "BL-2203",
      "status": "unchanged",
      "reason": ""
    },
    {
      "row": 7,
      "sku": "BP-5100",
      "status": "rejected",
      "reason": "return_window_days is more than 30: 45"
    },
    {
      "row": 8,
      "sku": "SL-0907",
      "status": "unchanged",
      "reason": ""
    },
    {
      "row": 9,
      "sku": "CR-6100",
      "status": "unchanged",
      "reason": ""
    },
    {
      "row": 10,
      "sku": "CR-6100",
      "status": "duplicate",
      "reason": "same as row 9"
    },
    {
      "row": 11,
      "sku": "SP-8000",
      "status": "rejected",
      "reason": "conflicting rows for SP-8000"
    },
    {
      "row": 12,
      "sku": "SP-8000",
      "status": "rejected",
      "reason": "conflicting rows for SP-8000"
    },
    {
      "row": 13,
      "sku": "TW-0001",
      "status": "unchanged",
      "reason": ""
    },
    {
      "row": 14,
      "sku": "MT-7700",
      "status": "rejected",
      "reason": "unknown category: Fitness"
    },
    {
      "row": 15,
      "sku": "KN-2400",
      "status": "rejected",
      "reason": "description is empty"
    },
    {
      "row": 16,
      "sku": "AF-9100",
      "status": "unchanged",
      "reason": ""
    }
  ],
  "deleted": [],
  "counts": {
    "new": 0,
    "changed": 0,
    "unchanged": 9,
    "duplicate": 1,
    "rejected": 5,
    "deleted": 0
  }
}
{
  "file": "catalogue_2026-12-08.csv",
  "status": "failed",
  "error": "missing column: description",
  "rows": [],
  "deleted": [],
  "counts": {
    "new": 0,
    "changed": 0,
    "unchanged": 0,
    "duplicate": 0,
    "rejected": 0,
    "deleted": 0
  }
}
```

---

## 5. Answers

**1. Price and stock.**
The product index only keeps knowledge: name, category, description and return rules. The kettle's price drop and the flip-flops selling out don't change any of that, so `unchanged` is right. If I re-indexed every time price or stock moved, I would re-embed products all day and it would still be out of date a few minutes later. The assistant gets today's price and stock live from the pricing and stock services (a tool call, like `get_order()`), at the time the customer asks.

**2. Timestamps vs hashes.**
A pipeline that trusts `updated_at` would think SH-4521 changed, then re-chunk and re-embed it and replace the old chunks, even though the text is exactly the same. With 50,000 products re-saved every night, that is 50,000 re-embeddings every night. That wastes money and time, and gives more chances to fail halfway. With a content hash the 50,000 re-saves cost nothing, and only products with real content changes get processed.

**3. A rejected update.**
The assistant will say 15 days, because that is what the index has. The 45 is probably a typo, and if it were published every customer would be promised 45 days. So keeping the last good value is acceptable for a short time, but it could be out of date if 45 is actually correct, so it should be fixed fast. The alert is a data quality alert (SKU BP-5100, field return_window_days, value 45, out of range 0 to 30). It goes to Merchandising (content owner) as a ticket for the next working day, and the AI platform team also gets it. Next: Merchandising checks the correct value and fixes the source, the next run (or a manual run) sees a valid changed row, and BP-5100 becomes `changed`.

**4. Conflicting rows.**
The two SP-8000 rows disagree (12-hour vs 20-hour battery, different price) and nothing in the file says which one is right. Row order doesn't mean anything, so picking the first or last would just be a guess. The last row has a newer updated_at, which is tempting, but it could also be a mistake, and a wrong guess goes to every customer. Rejecting both keeps the last known good version and sends the problem to a person. To pick safely the source would have to send only one row per SKU, or give a version / revision number (or a trusted updated_at with an agreed rule like "newest wins").

**5. A broken file.**
My function would think the other 8 products are gone from the file and delete all 8 from the index, so the assistant would suddenly know nothing about them. A guard I would add: compare the row count with the previous run / index size, and if deletions go above a limit (say 20% of the index) or the count drops sharply, fail the run, leave the index alone and alert someone. The export could also send a row count or checksum that the pipeline checks. Other options: only delete a SKU after it is missing in two runs in a row, or build the new index separately and switch only if all checks pass.

**6. Which return window applies?**
No, it can't. The index only has the current value (7 days). It doesn't know that the window was 10 days when the customer bought on 2 Dec, and normally the rule at the time of purchase applies. The customer could be told 7 days (until 9 Dec) when they may really have until 12 Dec. Fix: keep history in the index, for example a version with `effective_from` for every change in the return window (10 days until 7 Dec, 7 days from 7 Dec), and use the purchase date from the live order lookup to choose the right one. Even better is to add `return_by` to the order record when it is bought, calculated by the pipeline like `expected_by` for refunds, so the model only reads the date and never calculates it.

"""ShopCo catalogue pipeline: ingest one catalogue file into the product index."""
import csv
import hashlib
import json
import os

CATEGORIES = ["Audio", "Bags", "Footwear", "Home", "Kitchen"]
REQUIRED_COLUMNS = ["sku", "name", "category", "description", "returnable",
                    "return_window_days", "price_inr", "stock", "updated_at"]

# only these 5 go in the index (no price, stock or updated_at)
STORED = ["name", "category", "description", "returnable", "return_window_days"]


def make_hash(item):
    text = json.dumps([item[k] for k in STORED])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_row(row):
    """Check one row against the rules. Returns (item, reason). reason is "" if the row is ok."""
    if row["sku"] == "":
        return None, "sku is empty"
    if row["name"] == "":
        return None, "name is empty"
    if row["description"] == "":
        return None, "description is empty"

    # category: ignore case, store the spelling from the list
    category = None
    for c in CATEGORIES:
        if c.lower() == row["category"].lower():
            category = c
    if category is None:
        return None, "unknown category: " + row["category"]

    r = row["returnable"].lower()
    if r != "yes" and r != "no":
        return None, "returnable must be yes or no, got: " + row["returnable"]
    returnable = (r == "yes")

    days = row["return_window_days"]
    if not (days.isascii() and days.isdigit()):
        return None, "return_window_days is not a whole number: " + days
    days = int(days)
    if days > 30:
        return None, "return_window_days is more than 30: " + str(days)
    if not returnable and days != 0:
        return None, "not returnable but return_window_days is " + str(days)

    item = {
        "name": row["name"],
        "category": category,
        "description": row["description"],
        "returnable": returnable,
        "return_window_days": days,
    }
    return item, ""


def failed_report(csv_path, error):
    return {
        "file": os.path.basename(csv_path),
        "status": "failed",
        "error": error,
        "rows": [],
        "deleted": [],
        "counts": {"new": 0, "changed": 0, "unchanged": 0,
                   "duplicate": 0, "rejected": 0, "deleted": 0},
    }


def ingest(csv_path: str, index_path: str) -> dict:
    """Ingest one catalogue file into the product index at index_path. Return the run report."""

    # ---- read the file (nothing is written until the very end) ----
    try:
        with open(csv_path, newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            header = next(reader, [])
            header = [h.strip() for h in header]
            lines = []          # (line number, row as a dict)
            last = reader.line_num
            for cells in reader:
                line_no = last + 1
                last = reader.line_num
                if len(cells) == 0:     # empty line, skip
                    continue
                row = {}
                for i in range(len(header)):
                    if i < len(cells):
                        row[header[i]] = cells[i].strip()
                    else:
                        row[header[i]] = ""
                lines.append((line_no, row))
    except Exception as e:
        return failed_report(csv_path, "cannot read file: " + str(e))

    # whole file is wrong if a column is missing
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if len(missing) > 0:
        return failed_report(csv_path, "missing column: " + ", ".join(missing))

    # ---- load the old index ----
    old_index = {}
    if os.path.exists(index_path):
        try:
            with open(index_path, encoding="utf-8") as f:
                text = f.read()
            if text.strip() != "":
                old_index = json.loads(text)
        except Exception as e:
            return failed_report(csv_path, "cannot read index: " + str(e))
    new_index = dict(old_index)

    # ---- find duplicate / conflicting SKUs ----
    copies = {}     # sku -> list of rows
    for line_no, row in lines:
        if row["sku"] != "":
            copies.setdefault(row["sku"], []).append(row)

    conflicting = set()
    for sku in copies:
        for other in copies[sku]:
            if other != copies[sku][0]:
                conflicting.add(sku)

    # ---- go through every row ----
    report_rows = []
    counts = {"new": 0, "changed": 0, "unchanged": 0,
              "duplicate": 0, "rejected": 0, "deleted": 0}
    first_line = {}     # sku -> line of its first copy

    for line_no, row in lines:
        sku = row["sku"]
        status = ""
        reason = ""

        if sku in conflicting:
            status = "rejected"
            reason = "conflicting rows for " + sku
        elif sku in first_line:
            status = "duplicate"
            reason = "same as row " + str(first_line[sku])
        else:
            if sku != "":
                first_line[sku] = line_no
            item, reason = check_row(row)
            if item is None:
                status = "rejected"
            elif sku not in old_index:
                status = "new"
                item["hash"] = make_hash(item)
                new_index[sku] = item
            else:
                old = old_index[sku]
                same = True
                for k in STORED:
                    if old.get(k) != item[k]:
                        same = False
                if same:
                    status = "unchanged"
                else:
                    status = "changed"
                    item["hash"] = make_hash(item)
                    new_index[sku] = item

        counts[status] += 1
        report_rows.append({"row": line_no, "sku": sku, "status": status, "reason": reason})

    # ---- deletions: in the index but not in the file at all ----
    # (a rejected row still counts as "in the file")
    deleted = []
    for sku in old_index:
        if sku not in copies:
            deleted.append(sku)
            del new_index[sku]
    counts["deleted"] = len(deleted)

    # ---- save the index at the end, only if something changed ----
    if new_index != old_index or not os.path.exists(index_path):
        try:
            tmp = index_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(new_index, f, indent=2, ensure_ascii=False)
            os.replace(tmp, index_path)    # so a crash can't leave half a file
        except Exception as e:
            return failed_report(csv_path, "cannot write index: " + str(e))

    return {
        "file": os.path.basename(csv_path),
        "status": "success",
        "error": None,
        "rows": report_rows,
        "deleted": deleted,
        "counts": counts,
    }


if __name__ == "__main__":
    if os.path.exists("product_index.json"):
        os.remove("product_index.json")          # start from an empty index each time
    for name in ["catalogue_2026-12-06.csv", "catalogue_2026-12-07.csv",
                 "catalogue_2026-12-07.csv", "catalogue_2026-12-08.csv"]:
        report = ingest(name, "product_index.json")
        print(json.dumps(report, indent=2))

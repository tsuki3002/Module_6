# Module 6 Task: Questions and Answers

**1. Price and stock.** KT-4588's price dropped and SL-0907 sold out, but the report says `unchanged` for both. Why is that right? Where does the assistant get today's price and stock from instead?

Price and stock aren't stored in the index, so a change in them is not a change to the product, and the assistant gets today's price and stock live from the pricing and stock services.

---

**2. Timestamps vs hashes.** SH-4521's `updated_at` changed and nothing else did. What would a pipeline that trusts `updated_at` have done? What would that cost if the catalogue had 50,000 products and every one was re-saved each night?

A pipeline that trusts `updated_at` would re-process SH-4521 for no reason, which at 50,000 products re-saved every night means 50,000 pointless re-embeddings, while a hash only processes products whose content really changed.

---

**3. A rejected update.** BP-5100's new return window (45 days) was rejected, so the index still says 15. Tonight a customer asks the assistant about returning that backpack. What does it say, and is that acceptable? Which alert should fire, to whom, and what should happen next?

The assistant would say 15 days (the last good value), which is acceptable for a short time, and a data-quality alert should go to Merchandising to fix the 45 in the source so the next run picks it up.

---

**4. Conflicting rows.** Why reject both SP-8000 rows instead of keeping the first or the last? What would the source have to send so the pipeline could pick safely?

Nothing says which SP-8000 row is right, so rejecting both keeps the last good version, and the source should send one row per SKU or a version number so the pipeline can choose.

---

**5. A broken file.** The 8 Dec file has a renamed column, so the run fails. Now imagine the columns were fine, but the export stopped halfway and the file had only those 3 rows. What would your function do to the other 8 products? What guard would you add?

My function would delete the other 8 products because they're missing from the file, so I'd add a guard that fails the run and alerts someone if the row count drops sharply (for example, more than 20% of the index would be deleted).

---

**6. Which return window applies?** HP-4710's return window changed from 10 to 7 days on 7 Dec. A customer who bought the headphones on 2 Dec asks how long they have to return them. Can the assistant answer correctly from your index? If not, what would you change in the pipeline or the index?

No, the index only holds the current 7 days, so I'd keep the return-window history with effective dates and use the purchase date from the live order lookup, or store a `return_by` date on the order.

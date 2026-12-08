# Paper coverage (Admin → Content → Coverage)

One table of every course × term × exam slot: Quiz 1, Quiz 2, End Term FN, End Term AN.

| Symbol | Meaning |
|---|---|
| ✓ | Available on the site |
| ◐ | Partially available |
| ⏳ | Queued / processing |
| ! | Processing failed |
| 🔗 | Link known (catalog) but not processed yet |
| — | Marked "not offered" by an admin |
| ✗ | Missing |

* Click a ✗ cell → **Upload PDF for this slot** opens Upload PDFs with course, term, exam and FN/AN filled in, or mark the slot (or the whole term for that course) as not offered.
* Papers uploaded one by one, or many at once through **Catalog Sync** (Excel), appear automatically; the table is computed from the database each time it is opened.
* **Download Excel** builds `paper-coverage.xlsx` on demand (sheets: Coverage, Summary, Missing, Legend). Nothing is stored.
* **Add term** creates terms named like the catalog workbook sheets (`Jan 2027`, `May 2027`, `Sep 2027`).
* End Term papers without an FN/AN session fill the first free session and are flagged; set the session in Papers. The Upload PDFs form now has a Session field for End Term.

Cost: admin-only, a few light queries when the tab is opened, no background work, no public cache changes. The only new table, `coverage_mark`, holds just the "not offered" marks (migration `c3d8f2a10015`).

# Table ground truth

Hand-checked tables from real reports, used to compare table-structure
methods (text alignment baseline, table-structure models).

## Workflow

1. Create drafts (uses the stored layout placements):

   ```bash
   python -m evaluation.tables.drafts data/reports/VG.pdf --pages 11 12
   ```

2. For each `gt/<pdf>_p<page>_t<k>`:
   - compare the CSV with the PNG (the table as printed) and fix it;
   - in the JSON set `header_rows` (rows at the top that are column headers)
     and `status: "checked"`;
   - if one printed table was split into several drafts, merge them into
     one CSV and delete the other files.

3. Score:

   ```bash
   python -m evaluation.tables.score            # checked tables only
   python -m evaluation.tables.score --all      # include drafts
   ```

## CSV conventions

- One CSV row per table row; text exactly as printed (`(£0.53)`, `1,008,693`).
- Merged cell: text in its top-left cell, `<` in cells merged with the cell
  on the left, `^` in cells merged with the cell above.
- Footnote markers glued to labels (`Operating Charges*2`) may stay: the
  metric ignores them.
- A multi-line cell is **one** cell: join its lines with a space
  (`Operating charges (calculated on average price)`).

## Metric

Each value becomes a triple (row label, column header, value). A value
counts as correct only if both its row and its column (period) are right.

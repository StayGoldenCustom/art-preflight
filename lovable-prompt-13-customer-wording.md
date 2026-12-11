# Lovable prompt 13: Show the customer wording on Preflight results

Paste everything below the line into the Lovable project that runs Preflight and Slack /art.

---

The preflight service (rules 0.9.0, already live) now adds wording for the customer to every check with status "fail" or "attention". Nothing changes for "pass" or "not_checked" checks.

Each flagged check in the result's `checks` array now looks like this:

```json
{
  "id": "min_line_weight",
  "label": "Line weight",
  "status": "fail",
  "detail": "Lines thinner than 1 pt at print size will not hold on the screen. Thinnest found: 0.36 pt at print size. For the customer: \"Some lines are too thin to print at this size. Thickening them slightly or printing the design a bit larger will fix it.\"",
  "customer": "Some lines are too thin to print at this size. Thickening them slightly or printing the design a bit larger will fix it.",
  "highlight": "overlay_min_line_weight"
}
```

- `customer` is new and optional. It's the plain-language line the Account Executive can pass on.
- `detail` already ends with `For the customer: "..."`, so if you show `detail` as-is everything still works. The steps below just make it read better.

Please make these changes:

1. **Preflight results page (web).** For each check that has `customer`:
   - Show the Account Executive's explanation: `detail` with the trailing ` For the customer: "..."` removed (strip from the last occurrence of ` For the customer: "` to the end).
   - Under it, show the customer line in a light quote block labelled **For the customer**, in quotation marks.
   - Add a small **Copy** button on the quote block that copies the `customer` text (without the quotation marks) to the clipboard and shows "Copied" for 2 seconds.
   - If a check has no `customer`, show `detail` exactly as now.

2. **Add "Copy all for customer"** at the top of the results, shown only when at least one check has `customer`. It copies every `customer` line, one per line, in the order the checks appear, skipping any line that starts with "Nothing needed from you" (those are fixed in house). If every customer line starts with "Nothing needed from you", hide the button.

3. **Slack /art results DM.** For each flagged check, show the explanation (with the trailing customer text removed, as above), then the customer line on its own line as a Slack quote:
   `> For the customer: "…"`
   Keep the rest of the DM as it is.

4. **Don't change anything else:** keep the highlights, fix buttons, statuses, summary and "Not checked yet" section as they are. Don't add the customer text to the summary.

5. **Older saved results** (from before rules 0.9.0) have no `customer` field. They must still display as before.

Test with a screen print file at "Up to 4 x 4" that fails line weight (for example Halifax Tides FC- Jawslyn back 2026.eps). The Line weight item should show the explanation, the quote block and a working Copy button, and the Slack DM should show the quoted customer line.

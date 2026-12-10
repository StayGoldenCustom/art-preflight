# Artwork Preflight: Spec v0.1

Checks whether a piece of artwork is ready for screen print, DTF or embroidery at a chosen size. It runs from the Magic Art Engine (web) and from Slack (`/art`). Both call the same preflight service and get the same result.

Rules and thresholds live in `preflight-rules.json`. Change them there, not in code.

## Inputs

| Field | Values |
|---|---|
| File | AI, PDF, EPS, SVG, PNG, JPG, PSD |
| Method | Screen print, DTF, Embroidery |
| Size | Up to 4" x 4" (all three) · Up to 12" wide (screen print, DTF) · Hat: up to 4" wide x 2.5" high (embroidery, DTF) |

Clipping masks and pattern fills are a **fail** for every method. Pattern fill fix: export a high-resolution PNG of the area where the pattern is applied. For DTF and embroidery the PNG is the final file. For screen print the PNG is an intermediate step and must then be vectorized. Screen print's 5 colour limit counts highlight white (underbase is out of scope).

| Final size (optional) | Width or height in inches. Must fit the size option. |

The size picker only shows sizes allowed for the chosen method. The size option is a maximum, not a target.

**Sizing rule:** art is never enlarged unless a final size is entered.
- Final size entered: checked at exactly that size.
- No final size, vector: checked at its own artboard size, reduced only if it's bigger than the size option.
- No final size, raster: checked at the largest size it prints well (300 DPI), reduced only if that's bigger than the size option. The resolution check then says how large it can go.

The result includes `sizing: {basis, note}` so the Account Executive can see which size was used.

## How the check runs

1. **Intake.** Detect file type. AI files saved without PDF compatibility come back as `cannot_check` with instructions to re-save.
2. **Normalize.** Trim to visible art bounds. Flag if the artboard has a lot of empty space. Apply the sizing rule above. Every measurement after this is at that size.
3. **Measure.** Deterministic checks: line weights, transparency, clipping masks, pattern fills, embedded images, colour count, gradients, DPI, background, alpha analysis, CMYK gamut.
4. **Judge.** Claude vision looks at a render for things that need judgement: photo-realistic detail, readable text, fine detail risk for embroidery. It also writes the plain-language summary.
5. **Overlay.** Produce a highlight image marking problem areas (semi-transparent zones, out-of-gamut colour, thin lines, masks).
6. **Suggest.** Each problem carries a suggested fix. Where the fix is a Magic Art Engine tool, the result includes a button. Fixes are never run automatically.

## Statuses

- **pass**: good to go
- **attention**: Account Executive should look, may be fine
- **fail**: needs fixing before production
- **cannot_check**: couldn't inspect (bad file, AI without PDF compatibility)
- **not_checked** (per check only): threshold not set yet, or the visual review was unavailable. Doesn't affect the verdict.

Overall verdict = the worst status among the checks.

Images in the service response are PNG data URIs; Lovable stores them and swaps in storage paths (prompt 9).

## Fixed files

When a fix produces a file, return **PDF or EPS**. Avoid SVG.

## Result format

Both the web page and Slack render this. `sample-result.json` (next to this file) is a real result from the live service: a DTF check with two "attention" checks, two overlays, a manual fix and two not-checked items. Build against that file, not a hand-written example.

Fields:

| Field | What it is |
|---|---|
| `job_id`, `rules_version`, `method`, `size_preset` | Echo of the request and the rules version used |
| `file` | `name`, `type` (ai, pdf, eps, svg, png, jpg, psd), `kind` (vector or raster), `px` for raster |
| `final_size_in` | `{w, h}` in inches: the size the art was checked at |
| `sizing` | `basis` (entered, artwork or reduced) and `note`, a sentence to show next to the size |
| `verdict` | pass, attention, fail or cannot_check |
| `summary` | 1 to 3 plain sentences for the Account Executive |
| `checks[]` | `id`, `label`, `status` (pass, attention, fail, cannot_check, not_checked), `detail`, optional `highlight` (an images key), optional `fix` (a fix_id), optional `from_review` |
| `fixes[]` | `fix_id`, `label`, `tool` (vectorize, clean_redraw or null), `manual`, `pre_step`, `output`, `sop`, `for_checks`. Manual fixes tell the Account Executive to send the file to management for rework (Matt, December 2026); `sop` is kept for reference but not shown. |
| `images` | `preview` plus `overlay_<check id>` per highlight. PNG data URIs from the service; Lovable swaps them for storage paths (prompt 9). Overlays are transparent PNGs the same size as the preview. |
| `skipped` | Labels of checks not run yet |
| `notes` | Technical notes; don't show to users |
| `review` | `{done, by}`; see prompt 10. `review_context` is for the service only. |

`not_checked` never counts toward the verdict. A `cannot_check` result (for example an AI file saved without PDF compatibility) has only `verdict`, `summary` and usually one check explaining why; there's no preview or size.

## Open questions

1. DTF tolerances: edge softness, semi-transparent area %, gamut distance. Starting values are in the rules file marked `proposed`.
2. Embroidery fine detail and spacing minimums: to be calibrated from your artwork + DST pairs.
3. Minimum fine detail for DTF colour art vs all-white art.

## Not in scope

- Underbase decisions for screen print
- Garment colour
- Pricing or turnaround

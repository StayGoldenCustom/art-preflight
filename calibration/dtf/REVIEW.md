# DTF calibration review with Matt (2026-12-10)

Nine files from the DTF queue, each checked at 4x4" and 10x10". Pages: `make_dtf_review_page.py <n>`, preview config "dtf-review".

## 1. Hooked On BJJ white text logo - DFT.pdf
- Mint green outside CMYK: **OK, don't flag.** "Nobody ever really notices mint."
- Black flagged as outside CMYK: **wrong. Black is OK.** Fixed: neutral blacks and greys are never flagged.
- File name says WHITE but art is full colour: **flag, don't fail.** Names never cause a fail. Added `name_colour` (attention).
- Large unbroken areas (heat box): **drop it.** "Not a printing problem, it's a sales problem." Check removed.

## 2. stoked pizza.eps
- Soft-edge flag on vector art: **wrong.** Soft-edge and semi-transparency checks now only run on vector files that contain placed images, transparency or gradients.
- Knocked-out distress "holes" under 1 pt: **acceptable for DTF.** Not flagged.
- 10x10 pass: agreed.

## 3. Adam Cousins coumac farms.pdf
- Gold dashes: **OK.** A big chunk is connected, so they stick.
- Black outline on the cow's back: **fine.** It was added to thicken the yellow. Measure the whole width across touching colours (no gap), not one colour's width.
- Tail hairs and grass: **OK** given the total thickness of yellow plus black.
- Change: DTF thin-line check now flags only separate pieces that are thin all the way through, measured across all touching colours.

## 4. Canadian Golfing Club Main Logo - DFT WHITE.pdf
- Clean at both sizes: **agreed.** Name says white and art is white, no flag.

## 5. WAAYWOOD back print crewnecks.ai
- Table and chairs at 10x10: **OK.** Added: a separate thin piece at least 0.5" across holds (table is 0.5 to 0.65" across at 10", under 0.3" at 4").
- **Anything not #FFFFFF is choked by default**, so light colours (this cream) are held to the 2 pt colour limit. White now means pure #FFFFFF only.
- **Tiny halftone dots: flag with a warning to reduce the choke.** New check `halftone_dots`: 50+ coloured dots with a typical size under 1 pt. Waaywood dots are about 0.4 pt at 4" (flagged) and 1.0 pt at 10" (not flagged).

## 6. Milford House photo.png
- Full photo with its background: **acceptable.** Now passes with a note that it prints as a rectangle.
- **300 DPI is required for a pass on raster**, photos included. 10x10 (200 DPI) stays a fail.
- Colour check (Claude, from logos 1, 7, 8): every colour flag across the nine files was a shift of about 11 (mint, dark navy, dark olive). Limit raised from 10 to 15 and very dark colours excluded. No file in this set now gets a colour flag. Confirm with Matt on logo 7.

## 7. Caseley Brothers.png
- Soft outer edge (attention) and 10x10 121 DPI fail: **agreed.**
- Colour limit 15 with very dark colours excluded: **agreed** (check again when a neon comes through).

## 8. MacDonald Christmas Vacation.png
- Soft edges, crop, 10x10 155 DPI fail: **agreed.**
- Off-white text (#FDFCF5): **flag it.** New check `off_white` (attention): 5%+ of the art near-white but not #FFFFFF.
- Few loose specks are worded "tiny specks", not "halftone dots" (under 500).

## 9. Gonna Have To Bleed.png
- "Large semi-transparent areas, 15%": **wrong.** These were normal smoothed edges of fine line art. Soft-edge checks now measure at the file's own resolution instead of shrinking to 300 DPI first (shrinking blurred thin strokes into grey).
- Tiny loose specks (drip trails), short separate strokes, 10x10 196 DPI fail: **agreed.**
- Follow-up: soft edges are now measured as semi-transparent pixels more than 2 of the file's own pixels from solid art. Results: MacDonald keeps its soft-area flag (fronds, text halo); Bleed drops to a 2% soft-edge note; Caseley's edge turned out to be a 1 px anti-aliasing rim, so its soft-edge flag (agreed on logo 7) no longer appears.

## Summary (rules 0.7.0)
- Removed: large solid areas (heat box), soft-edge checks on pure vector art.
- Colour: limit 15 (was 10); blacks, greys and very dark colours never flagged.
- Thin lines: only separate pieces thin all the way through; width across touching colours; pieces 0.5"+ across hold; pure #FFFFFF holds at 1 pt, every other colour (light ones included) 2 pt.
- New: tiny halftone dots and specks (reduce the choke), off-white not #FFFFFF, file name says white on colour art. All attention, never fail.
- Full photos: background acceptable. Raster: 300 DPI required for a pass.

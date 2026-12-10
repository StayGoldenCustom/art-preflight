# Embroidery bad-example review with Matt (2026-12-10)
Files 2.png to 15.png = examples 1 to 14. Checked at 3.5" on the long side.

## 1. Galaxy Gardens (2.png): confirmed by Matt
- Gradients and glow in the galaxy (purple to orange/yellow core): needs flat bands
- Tiny stars under 1 mm: dropped or knots
- Thin white leaf slits and swirl edges: gaps close up
- Small text ("PLANT SHOP" ~0.15"), fine serifs
- Colours about 8 to 10, over the limit
- Low-res file (147 px): measurements unreliable
Preflight today: texture attention only. Gaps: no embroidery resolution warning; gradients across colours slip past shading and colour count.

## 2. US Army MP 561st Veteran (3.png): confirmed by Matt
- Photo-real metallic pistols: fail as supplied, needs redraw
- Tiny unit emblem, superscript "st", thin rings: attention
- Gradient sunburst background: attention (Matt: yes)
- Low-res (231 px)

## Refinements built after 1 and 2 (rules 0.4.0, deployed 2026-12-10, revision sg-preflight-00010)
- Embroidery min_resolution: attention under 150 DPI at the checked size (raster only)
- mixed_background: attention when the opaque canvas edge isn't one solid colour
- Measured gradient check tried and dropped: smooth-ramp share didn't separate good jobs (West River 26%, beetle 25%) from bad (12 to 51%); gradients stay with the visual review plus texture/shading
- 12 good jobs unchanged; every bad example now flags at least one item

Review pages: `review/ex<N>.html`, built by `calibration/make_review_page.py <N>` from `notes.json`.

## 3. Spaceballer (4.png): confirmed by Matt
- Hatched / engraving-style art: FAIL. Message must say detail will need to be reduced.
- Black background art like this: fine (no garment-colour question).
- Rest of the read agreed.
- Built: hatching added to the visual review (has_hatching, optional for older callers) as embroidery fail "Detail will need to be reduced". Rules 0.4.1, deployed (revision sg-preflight-00011). Measured hatching tried and dropped: per-colour thin-feature share was 24 to 96% on good jobs (edge pixels form thin colour bands).

## 4. Blue Claw (5.png): confirmed by Matt
- Photo of a sign/garment: fail, "ask for the original logo file". Built as visual-review check photo_of_object (rules 0.4.2).
- Thin letter outlines, 0.1" text, fine crab detail, busy background, low res: attention.

## 5. Cyberbaby (6.png): confirmed by Matt
- Contact details (address, phone, website, email): remove for embroidery. Built as visual-review fail contact_details.
- Wide banner at small size: suggest larger placement or request a stacked version. Built as aspect_ratio attention: ratio >= 2.5, short side < 1.5", only when text or fine detail is too small; not for hats. (Unconditional version flagged 6 of 12 good jobs, so it's tied to small detail.)
- Rules 0.4.3.

## 6. Three headshots (7.png): confirmed by Matt
- Photos of people: can't be done. Built as visual-review fail photo_of_people (suggests DTF). Rules 0.4.4.

## 7. Long Beach seal (8.png): confirmed by Matt
- Detailed centre: simplify it (don't refuse, don't force a bigger size). fine_detail message now says the digitizer will simplify and to tell the customer. Rules 0.4.5.

## 8. Craft Menagerie (9.png): confirmed by Matt
1. Distressed lettering: FAIL (new visual-review check `distressed`)
2. Thin vine: flag, don't fail; can be a running stitch or two (min_line_width message updated)
3. Tiny leaves and flowers: simplify (fine_detail attention)
4. Thin script strokes: flag, likely doable (attention)
5. Small text under 0.25": FAIL (min_text_height now fail)
6. Low resolution (<150 DPI): FAIL (min_resolution now fail)
Rules 0.5.0.

## 9. Threads (10.png): confirmed by Matt (resolution, hatching, small tagline fail; thin stems attention)

## 10. Handmade Workshop soap/candle (11.png): confirmed by Matt
- Dashed or stitched-look borders: fine, no flag (visual review told not to list them; deployed revision 00017).


## 11. Handmade Workshop scissors (12.png): confirmed by Matt

## 12. Handmade Workshop thimble (13.png): confirmed by Matt

## 13. Workshop preserve jar (14.png): confirmed by Matt

## 14. Handmade Workshop hands (15.png): confirmed by Matt

---

# Summary of the review (rules 0.5.0, live as revision sg-preflight-00017)

New embroidery checks
| Check | Result | How it's found |
|---|---|---|
| Resolution under 150 DPI | Fail | Measured (raster at the checked size) |
| Background that isn't one solid colour | Attention | Measured (opaque canvas edge not uniform) |
| Hatching / engraving-style shading | Fail: "detail will need to be reduced" | Visual review |
| Photo of a sign, shirt or patch | Fail: "ask for the original logo file" | Visual review |
| Contact details (address, phone, website, email) | Fail: "remove for embroidery" | Visual review |
| Photos of people | Fail: "can't be embroidered", suggests DTF | Visual review |
| Distressed / grunge texture | Fail: "ask for a clean version" | Visual review |
| Long, narrow logo with small detail | Attention: "larger placement or stacked version" | Measured shape, raised only when text or fine detail is too small; not for hats |

Changed
- Text under 0.25": attention -> Fail
- Thin lines under 1 mm: stays Attention; message says running stitch or thickened, usually doable
- Fine detail: Attention; message says the digitizer will simplify and to tell the customer
- Texture: Attention, no highlight
- Dashed or stitched-look borders: not flagged (running or bean stitch)
- Black-background art like Spaceballer: fine

Tried and dropped (didn't separate good from bad on the 12 good jobs)
- Measured gradient ramps
- Measured hatching (per-colour thin-feature share)

Known limits
- Line width is measured on the outline of the art, not between colours, so outlines and hatching inside a shape rely on the visual review.
- Under about 100 DPI, 1 mm is 2 to 4 pixels, so line measurements are rough; the resolution fail covers this.

Tests: 49 pass. The 12 good sew-out jobs give the same results as before the review.

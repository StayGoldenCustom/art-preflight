# Screen print calibration, 2026-12-11

Matt and Claude reviewed 12 queue files at 4x4" and 10x10" (long side fitted). Rules 0.7.0 -> 0.8.0.

## Decisions (Matt)

| # | Decision | Rule now |
|---|---|---|
| 1 | Studio Locomotion: clean pass | (no change) |
| 2 | Kelowna: 99.6% opacity fill is solid | Opacity 99% and up counts as solid (pdfscan) |
| 3 | Cameron: hidden 0.1 pt grey Image Trace outlines | New `trace_outlines` (attention): hairline strokes under 0.25 pt at print size tracing filled shapes. Not a line weight problem, not an ink |
| 3 | Cameron: tiny specks shouldn't fail | Thin parts under 0.5% of the design pass as specks |
| 4 | Dog Pound: fine detail joined to bigger shapes still prints, less defined | Thin parts of a shape at least 4x their area: attention |
| 5 | Strong Tides: same-colour stroke is part of the shape | Strokes matching the fill colour of the shape they trace are ignored |
| 6 | Kids Fox Trot: measure per colour | Line weight measured one ink (screen) at a time |
| 6 | Kids Fox Trot: artboard-sized rectangle is background | Plain rectangle exactly filling the artboard behind everything = background (attention to confirm). Colours within delta E 15 of it count as the garment |
| 7 | Timber Ship: low-res raster | New `vectorize_source` (attention, Clean & Redraw): raster under 150 DPI at print size |
| 9 | GREENTONE: plain and rich black are one ink | Very dark neutrals (L* < 20, chroma < 10) merge into one black. Spot-colour files read inks from the render |
| 11 | Inn at Bay Fortune 10x10: attention, busy print, loss not noticed; 1% is OK | Standalone thin pieces 1%+ of one screen: fail under 6" long side, attention at 6" and up |
| 12 | Halifax Tides: flag tiny dot textures | New screen print `halftone_dots` (attention): 500+ dots under 1 pt, median under 1 pt |

Claude's error, disclosed to Matt: the first 10x10 numbers given for the Inn were measured at 12" x 14.2". Corrected before the rule was set.

## Final results (rules 0.8.0)

| File | 4x4 | 10x10 |
|---|---|---|
| Studio Locomotion | pass | pass |
| Kelowna Boot Camp | pass | pass |
| Cameron Nickerson | fail (hatching) | attention (trace outlines) |
| Dog Pound | attention (attached detail) | pass |
| Strong Tides | pass | pass |
| Kids Fox Trot | attention (background, attached detail) | attention (background) |
| Timber Ship (PNG) | fail (raster) + low-res note | fail (raster) + low-res note |
| Ships n Giggles | attention (attached detail) | pass |
| GREENTONE | pass (3 colours) | pass |
| Handpie | fail (standalone detail) | pass |
| Inn at Bay Fortune | fail | attention (standalone detail, dots) |
| Halifax Tides | fail | attention (dots) |

Tests: 69 pass, including tests/test_screenprint_rules.py (10 new).

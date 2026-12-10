<!-- Posted to Knowledge Hub 2026-12-10: Sales Team, /sop/preflight-magic-art-engine-and-slack. Edit there; this file is the original draft. -->

*Check a customer's artwork for screen print, DTF or embroidery in under a minute, on the web or in Slack*

## What it is

Preflight is the fourth tool in the [Magic Art Engine](/sop/magic-art-engine). Upload a customer's file, pick the decoration method and size, and it tells you whether the art is ready to produce, what needs a look, and what has to be fixed first. It measures the file (resolution, line widths, colours, backgrounds, masks) and then an AI review looks at it the way a person would (gradients, photos, small text, fine detail).

It replaces the manual checks in [PREFLIGHT - raster/bitmap art](/sop/preflight-raster-bitmap-art) and [PREFLIGHT- Vector art](/sop/preflight-vector-art) for most files. Those articles still explain *why* each rule exists.

## When to run it

- When a customer sends artwork, before you quote the decoration method or build a mockup. A fail found now is a five-minute email; a fail found in production is a reprint.
- Again on the final file before the order goes into production, as part of [Art Approval](/sop/art-approval).

## How to run it

### On the web

1. Go to [artwork.staygolden.ca/art-engine](https://artwork.staygolden.ca/art-engine) and open **Preflight**.
2. Upload the file.
3. Pick the **method**: Screen print, DTF or Embroidery.
4. Pick the **size option** (see below).
5. Optional: enter the **final width or height** the customer wants. Leave it blank to check the art at its own size.
6. Run it. The result shows on the page with the problem areas highlighted.

### In Slack

1. Type `/art` in any channel or DM and choose **Preflight**.
2. Fill in the same fields: file, method, size option, and the optional final size.
3. Press **Run**. You'll get a "Working on it…" message, then the result by DM from **Art Tools**, usually within a minute.

The result is only sent to you. Nothing goes to the customer.

### Files it accepts

AI, PDF, EPS, SVG, PNG, JPG and PSD.

- **AI files** must be saved with "Create PDF Compatible File" ticked, or Preflight can't read them. It will tell you if that's the problem.
- **PSD files** are checked using the flattened image. Hidden layers are ignored.

### Size options

| Size option | Methods |
|---|---|
| Up to 4" x 4" | Screen print, DTF, Embroidery |
| Up to 12" wide | Screen print, DTF |
| Hat: up to 4" wide x 2.5" high | Embroidery, DTF |

Size options are maximums. Art that's bigger is reduced to fit. **Art is never enlarged unless you enter a final size**, because enlarging is where resolution problems come from. If the customer wants it 3.5" wide, enter 3.5 so Preflight checks it at the size it will actually be produced.

## Reading the result

| Result | Means | What you do |
|---|---|---|
| ✅ Pass | Ready to produce at this size. | Carry on. |
| ⚠️ Needs attention | It can be produced, but something will change or needs a decision. | Read each item. Tell the customer what to expect, or fix it. |
| ❌ Fail | It can't be produced as supplied. | Fix it, or go back to the customer before quoting. |
| ⏸ Can't check | Preflight couldn't read the file. | Follow the message (usually re-save or re-export). |

**Highlights on the preview:** pink marks areas that fail, amber marks areas that need attention. Not every check highlights an area. Things like colour count, shading and texture apply to the whole design.

**"Not checked yet"** at the bottom lists checks that didn't run, usually because the AI review was unavailable or a limit hasn't been set yet. Use your own eye for those.

**The summary** at the top is written for you, not the customer. Put it in your own words before sending anything on.

## Fix buttons

Some results come with a button: **Vectorize this** or **Clean & Redraw this**. They run that Art Engine tool on the file and send you the new version. Nothing runs until you press the button.

- **Always compare the fixed file to the original** before using it. The tools can smooth away a detail the customer cares about.
- **Run Preflight again on the fixed file.** A fix for one problem doesn't guarantee the rest pass.
- Where there's no button, the fix needs a person. **Send the file to management for rework.**

## What it checks

### Every method

- **Fake transparent background** (a picture of the grey checkerboard, common from AI image tools): fail. Ask for a truly transparent PNG or the vector.
- **Empty space around the art**: needs attention. Crop it tight so the size entered is the size of the logo.
- **Clipping masks and pattern fills**: fail. They must be converted first.

### Screen print

- **Vector art required.** Raster files fail; use Vectorize.
- **5 ink colours maximum**, and highlight white counts as one.
- **Lines at least 1 pt** at print size.
- **No transparency or placed images** inside the vector file.
- **Fonts outlined** (attention if not).
- **Gradients** are printed as halftones. That's allowed, but confirm it's what the customer wants.
- **A background shape** needs confirming as the garment colour, not something to print.

### DTF

- **300 DPI at print size.** Under that you'll see blur and a white haze at the edges.
- **No background.** DTF prints every pixel, including a white or coloured box behind the logo.
- **Soft edges and semi-transparent areas** (glows, smoke, hair) get a white underbase and print lighter than expected.
- **Colours outside CMYK** (neons, strong oranges, some blues) will print duller. See [Art Approval](/sop/art-approval) on setting that expectation.
- **Large solid areas** will feel stiff and hot. Consider a mock halftone ([Action Seps DTX](/sop/action-seps-dtx)).

### Embroidery

Embroidery has the most rules, because thread can't blend, can't hold hairlines and sinks into the fabric.

**Fails (go back to the customer or rework before quoting):**

| Problem | What to tell the customer or do |
|---|---|
| Low-resolution file (under 150 DPI at the size entered) | Ask for a larger file or the vector. |
| Gradients, smooth shading or glows | Thread can't blend. The digitizer needs flat areas of colour. |
| Photo-realistic detail | Can't be reproduced in thread. |
| Photos of people (headshots, portraits) | Can't be embroidered. Suggest DTF instead. |
| Photo of a sign, shirt or patch instead of the artwork | Ask for the original logo file. |
| Hatched or engraving-style shading | Detail will need to be reduced to clean outlines and a few bold lines. |
| Distressed or worn texture | Thread can't show the wear. Ask for a clean version. |
| Contact details (address, phone, website, email) | Remove them for embroidery. They're too small to stitch. |
| Text under 0.25" tall | Make it bigger or remove it. Hats often need bigger. |
| More than 6 colours plus black and white | Reduce the colours. |

**Needs attention (usually doable, set the customer's expectation):**

| Item | What it means |
|---|---|
| Lines under 1 mm | Stitched as a running stitch or thickened to about 1 mm. Hairline details may be simplified. |
| Fine detail | Small shapes and tight gaps fill in. The digitizer will simplify them, so tell the customer to expect a simpler version. |
| Texture | The digitizer will simplify the texture into flat areas of colour. |
| Long, narrow logo with small text or detail | Suggest a larger placement, or ask the customer for a stacked version. |
| Background that isn't one solid colour | Ask for the logo on its own, or tell the digitizer which part to stitch. |

**Not a problem for embroidery:** a solid background colour (Preflight leaves it out of the size and checks), dashed or stitched-look borders (done as a running stitch), and white-on-black art when it's going on a dark garment.

## Limits

- **Preflight is a second pair of eyes, not the final word.** The AI review can miss things, especially on small or blurry files. If something looks wrong to you, trust that.
- **Line width is measured around the outside of the art.** Thin outlines *inside* a shape (outlined lettering, hatching) rely on the AI review.
- **On very small files** (a screenshot or a logo pulled from a website), the measurements are rough. That's why low resolution fails embroidery outright.
- **It doesn't check colour matching.** Pantone, CMYK and garment colour conversations still go through [Art Approval](/sop/art-approval).

## Related

- [Magic Art Engine](/sop/magic-art-engine): Clean & Redraw, Vectorize and Logo Remix
- [Art Approval](/sop/art-approval)
- [PREFLIGHT - raster/bitmap art](/sop/preflight-raster-bitmap-art) and [PREFLIGHT- Vector art](/sop/preflight-vector-art): the reasons behind the rules
- [Action Seps DTX](/sop/action-seps-dtx): mock halftones for DTF

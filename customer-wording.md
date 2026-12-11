# Customer wording for Preflight results

Each fail or needs-attention result shows the Account Executive's explanation, then: For the customer: "..."
Approved by Matt and deployed 2026-12-11 (rules 0.9.0). The wording lives in preflight-rules.json ("customer" keys); this file is a snapshot.

## Every method

| Check | Account Executive sees | For the customer |
|---|---|---|
| Empty space around art | Artwork has empty space around it. Crop tight so the print size is the art size. | "Nothing needed from you. There's extra empty space around the artwork, and we'll trim it so the print comes out at the size you expect." |
| More than one page | File has N artboards or pages. Only the first was checked. | "Your file has more than one page or artboard. Can you confirm which one you'd like printed?" |
| Fake transparency | The background is a picture of the transparency checkerboard... | "The background in this file is a picture of the grey and white checkerboard, not a real see-through background, so it would print. Can you send a PNG with a transparent background, or a vector file (AI, EPS, PDF or SVG)?" |

## Screen print

| Check | Account Executive sees | For the customer |
|---|---|---|
| is vector | Screen print needs vector art. | "Screen printing needs vector artwork (AI, EPS, PDF or SVG). If you don't have one, we can redraw the design for you." |
| vectorize source | The image is small for its print size ({dpi} DPI at {width} wide), so Vectorize will be guessing at the edges and fine texture. Clean & Redraw will likely give a better result. | "The image is fairly small for this print size. If you have a larger file or the original vector, please send it. Otherwise we'll redraw it so the edges print clean." |
| min line weight | Lines thinner than 1 pt at print size will not hold on the screen. | "Some lines are too thin to print at this size. Thickening them slightly or printing the design a bit larger will fix it." |
| min line weight (attached) | Fine detail under 1 pt is attached to bigger shapes ({pct} of the art). It will lose some definition but will still print. | "A few very fine details will print a little softer than they look on screen. The design will still print well." |
| min line weight (isolated) | Some fine detail under 1 pt stands on its own ({pct} of the art). It may fill in or drop out in places, but the design will still print. | "Some of the finest detail is very thin and may soften or drop out in places. The design will still print well overall." |
| min line weight (isolated_large) | Fine detail under 1 pt stands on its own ({pct} of one screen). Some detail will be lost, but at this size in a busy print it's unlikely to be noticed. | "Some very fine detail may soften in places, but at this size it's unlikely to be noticed." |
| halftone dots | Tiny dots in the texture ({n} dots, median {median} across) may drop out or fill in. Check the mesh for this print. | "The texture in this design uses very small dots, and some may soften or drop out when printed. The overall look will stay the same." |
| trace outlines | Every shape has a hairline outline left over from tracing ({n} found, {colour}). Remove the strokes before separating. They aren't counted as a line weight problem or an ink colour. | "Nothing needed from you. There are leftover outlines in the file that we'll clean up before printing." |
| no transparency | Semi-transparent fills or strokes can't be separated into solid ink colours. | "Parts of the design are see-through or faded. Screen printing uses solid inks, so those areas need to become solid colour or a fine dot pattern. We can adjust it, or you can send an updated file." |
| clipping masks | Clipping masks must be applied (Pathfinder > Crop, or Expand) before screens are made. | "Nothing needed from you. The file needs a small setup fix before production, and our art team will take care of it." |
| pattern fills | Pattern fills don't work in our screen making software. | "Nothing needed from you. The file needs a small setup fix before production, and our art team will take care of it." |
| embedded raster | A raster image is placed inside the vector file. | "Part of the design is a pixel image inside the vector file. Screen printing needs every part in vector (AI, EPS, PDF or SVG), so we'll need a vector version of that part or we can redraw it." |
| max colours | More than 5 ink colours. | "This design has more ink colours than we can screen print in one design. We can simplify the colours, or DTF printing can reproduce full colour." |
| gradients | Gradients will be printed as halftones. Halftones are allowed; confirm that's the intent. | "The colour fades in this design will print as a fine dot pattern, which is normal for screen printing. Just confirm that's the look you're after." |
| has background | Confirm the background is the garment colour and shouldn't print. | "Your artwork has a solid background. We'll treat it as the garment colour and won't print it, unless you'd like it printed." |
| live text | Text isn't outlined. Outline fonts so they don't substitute. | "Nothing needed from you. We'll convert the fonts in the file so the text prints exactly as designed." |

## DTF

| Check | Account Executive sees | For the customer |
|---|---|---|
| min resolution | Under 300 DPI at print size. Expect blur and a white haze at the edges. | "The image is lower resolution than this print size needs, so it would print blurry. Can you send a larger file or the original vector artwork (AI, EPS, PDF or SVG)?" |
| has background | Artwork has a background. DTF prints every pixel, including the background. | "Your artwork has a background, and DTF prints everything in the file, background included. Can you send a version with a transparent background, or let us know if the background should print?" |
| edge semi transparency | Soft edges wider than the allowed tolerance will show as a white line or haze. | "The edges of the design are soft or faded, which can show as a thin light outline on the shirt. A version with crisp edges will give the cleanest result." |
| large semi transparent area | Large semi-transparent areas (smoke, hair, glow) get a white underbase and print lighter than expected. | "Soft see-through areas (like smoke, glow or shadows) won't blend into the shirt colour. They'll print more solid and lighter than they look on screen." |
| out of gamut | Some colours (neons, strong oranges, some blues) are outside CMYK and will print duller. Consider screen print for an exact match. | "Some of the brightest colours (like neons or vivid oranges) will print a little duller than they look on screen. If an exact colour match matters, screen printing can get closer." |
| fine detail (colour) | Thin pieces in a colour other than pure white may not stick to the garment. Anything that isn't #FFFFFF gets choked, so the underbase may need its choke adjusted, especially at left chest size. | "Some very thin details may not print cleanly or hold up as well in the wash." |
| fine detail (white) | White lines under 1 pt are too thin to print reliably. | "Some of the white lines are too thin to print reliably and may break up. Thickening them slightly will help." |
| halftone dots | Tiny halftone dots may disappear when the underbase is choked. Reduce the choke for this print. | "The texture in this design uses very small dots, and some of the smallest may not print. The overall look will stay the same." |
| halftone dots (specks) | Tiny loose specks may disappear when the underbase is choked. Reduce the choke for this print. | "There are a few tiny specks in the artwork that may not print. They won't change how the design looks." |
| off white | Light areas are off-white ({hex}), not pure white, so they'll be choked like a colour. Change them to #FFFFFF if they're meant to be white. | "Some areas that look white are actually a very light grey or cream. Should those print as pure white?" |
| clipping masks | Clipping masks must be applied (Pathfinder > Crop, or Expand) before printing. | "Nothing needed from you. The file needs a small setup fix before production, and our art team will take care of it." |
| pattern fills | Pattern fills must be converted before printing. | "Nothing needed from you. The file needs a small setup fix before production, and our art team will take care of it." |
| name colour (white) | The file name says white, but the artwork has other colours. Check this is the right version. | "Can you confirm this is the right version of the file? The name says white, but the artwork has other colours." |

## Embroidery

| Check | Account Executive sees | For the customer |
|---|---|---|
| gradients | Gradients don't stitch. | "Colour fades can't be stitched. Thread comes in solid colours, so the design needs flat colour for embroidery." |
| clipping masks | Clipping masks must be applied (Pathfinder > Crop, or Expand) before digitizing. | "Nothing needed from you. The file needs a small setup fix before production, and our art team will take care of it." |
| pattern fills | Pattern fills must be converted before digitizing. | "Nothing needed from you. The file needs a small setup fix before production, and our art team will take care of it." |
| min resolution | Low-resolution file. Ask the customer for a larger file or a vector. At this resolution thin lines, small text and colours can't be judged, and the digitizer has too little to work from. | "The file is too small for us to see the detail clearly. Can you send a larger file or the original vector artwork (AI, EPS, PDF or SVG)?" |
| mixed background | The art sits on a background that isn't one solid colour (a gradient, photo, pattern or screenshot edge). Ask for the logo on its own, or tell the digitizer which part to stitch. | "The logo sits on a busy background. Can you send the logo on its own, or let us know which part you'd like stitched?" |
| aspect ratio | Long, narrow logo, so everything in it gets small. Suggest a larger placement, or ask the customer for a stacked version. | "Because the logo is long and narrow, its details will be quite small when stitched. A larger placement or a stacked version of the logo would stitch more clearly." |
| shading | Smooth shading, glows, gradients or photo detail found. Embroidery needs flat areas of colour. | "Embroidery uses solid thread colours, so the shading and soft blends in this design will be simplified into flat areas of colour." |
| texture | Stitch texture, shading or photo detail found. The digitizer will need to simplify it into flat areas of colour. | "The textured areas in this design will be simplified into solid areas of colour when stitched." |
| photo detail | Photo-realistic detail can't be reproduced in thread. | "Photo-style detail can't be reproduced in thread. DTF printing would capture this design much better." |
| hatching | Hatched or engraving-style shading found. Detail will need to be reduced: fine parallel and cross-hatched lines fill in when stitched, so the digitizer redraws them as a few bold lines or flat areas. | "Fine shading lines fill in when stitched, so those areas will be redrawn with fewer, bolder lines." |
| distressed | Distressed or worn texture found. Thread can't show the wear, so ask the customer for a clean version of the lettering or art. | "The worn or distressed texture can't be shown in thread. Do you have a clean version of the logo?" |
| photo of object | This looks like a photo of a sign, shirt or other item, not the artwork file. Ask the customer for the original logo file. | "This looks like a photo of the logo rather than the original artwork. Can you send the original logo file (AI, EPS, PDF, SVG or a high-resolution PNG)?" |
| contact details | Address, phone, website or email found. Remove contact details for embroidery: they're too small to stitch. | "The address, phone number or website is too small to stitch clearly, so we'd recommend leaving it out of the embroidery." |
| photo of people | Photos of people can't be embroidered. Faces need smooth skin tones and tiny features that thread can't reproduce. Suggest a different decoration method, such as DTF. | "Photos of people can't be embroidered, because thread can't capture faces and skin tones. DTF printing would reproduce the photo well." |
| max colours | More than 6 colours plus black and white. | "This design has more colours than we can stitch in one logo, so the number of thread colours will need to be reduced." |
| min text height | Text under 0.25" tall won't read when stitched. Make it bigger or remove it. Hats often need bigger. | "Some of the text is too small to stitch clearly. We'd suggest making it bigger or leaving it out." |
| min line width | Lines under 1 mm will be stitched as a running stitch or thickened to about 1 mm by the digitizer. Usually doable, but hairline details may be simplified. | "Some lines are very fine, so they'll be stitched slightly thicker or simplified. The logo will still look right." |
| fine detail | Small shapes, tight spacing and textures fill in or merge. The digitizer will simplify these areas, so let the customer know to expect a simpler version of the detail. | "Small details and tight spacing will be simplified a little when stitched, so expect a slightly cleaner version of the finest detail." |

# Lovable Prompts: Preflight + /art

Paste these one at a time, in order. Wait for each to work before sending the next. Prompts 1 to 4 build Preflight on the web with sample results. Prompts 5 to 8 add Slack. Prompt 9 connects the real preflight service once I've built it.

Before you start:
- Connect the project to GitHub (so Claude can read and review the code).
- Attach `preflight-spec.md` and `preflight-rules.json` to prompt 1, or paste them in.
- These prompts assume Magic Art Engine is already a Lovable project on Lovable Cloud. Confirmed by Lovable's answer to prompt 1 (December 2026), and prompts 1b, 4, 6 and 7 were updated from it.

---

## Prompt 1: Plan only (use Chat / Plan mode)

```
Don't write code yet. I'm adding a fourth tool, "Preflight", to Magic Art Engine, and later a Slack /art command that can run every tool (Preflight, Clean & Redraw, Vectorize, Logo Remix).

Read the attached preflight-spec.md and preflight-rules.json. Preflight checks whether artwork is ready for screen print, DTF or embroidery at a chosen size. The actual file analysis will run in a separate external service (Python) that I'm building elsewhere. Your job is the UI, the database, file storage, and the backend functions that call that service and, later, Slack.

Explain back to me:
1. How the existing Clean & Redraw, Vectorize and Logo Remix tools are structured (pages, backend functions, tables, storage, how credits are used).
2. The tables, storage bucket and backend functions you'd add for Preflight, reusing existing patterns.
3. How you'd structure things so Slack can later call the same backend functions as the web page without duplicating logic.

List the exact inputs each existing tool takes (field names, types, required/optional, file limits).
```

Send me Lovable's answer to step 1's question 1 and the input list. I'll use it to finalize the Slack forms.

---

## Prompt 1b: Lock down the existing tool functions (do this now)

Run this in the live Magic Art Engine project, not a copy, and only this prompt: no Preflight or Slack work yet.

Lovable's answer to prompt 1 showed that art-clean, art-vectorize and art-remix have `verify_jwt = false` and never check the caller, so anyone with the URL can spend the Lovable AI balance and the Vectorizer.ai account. Fix that before adding anything.

```
Secure the existing tool functions (art-clean, art-vectorize, art-remix). Don't change what they do or what they return.

1. Each function must accept a call only if one of these is true:
   - It carries a valid signed-in user's JWT (check it with supabase.auth.getUser in the function; keep verify_jwt = false in config so the second option still works).
   - It carries the header x-internal-key that matches a new secret INTERNAL_FUNCTION_KEY, compared in constant time. Only our own backend functions (the Slack ones, later) will use this. Never send it to the browser.
   Otherwise return 401 with { error: "Not signed in" }.
2. Move the shared request handling (auth check, CORS, the 402 "Usage limit reached" mapping) into one shared helper so all three functions use the same code.
3. Check the inputs on the server too, not just on the page: JPG or PNG only (check the file's first bytes, not just the data URL prefix), 10 MB max per image (decoded size), businessName required for art-remix, backgroundColor one of white, black, grey.
4. art-cleanup: make sure it can only be run by the scheduler or with the internal key, and add a daily schedule for it (pg_cron) if none exists. The cron job must read the key from Supabase Vault (vault.decrypted_secrets), never have it written into the migration file.
5. Make the art-outputs bucket private. It holds customer artwork and is currently public.
   - Storage policies: signed-in users can read any file in art-outputs (the team shares Recent files, same as the recent_files table today); users can upload to and delete from only their own {user_id}/ folder, checked with (storage.foldername(name))[1] = auth.uid()::text; backend functions use the service role.
   - recent_files: store only the storage path. If thumbnail_url holds a public URL, switch it to the path, and update existing rows with a migration that converts public URLs to paths.
   - Everywhere a saved output or thumbnail is shown or downloaded (Recent files, the result views, download buttons), create a signed URL when needed (1 hour). Batch the signing for lists with createSignedUrls.
   - Check that old public links stop working after the change.
6. Tell me which secrets you added. Generate INTERNAL_FUNCTION_KEY as a long random value; don't show it in chat.

Test that the three pages still work for a signed-in user (run, save, see in Recent files, download, delete), that calling a function with no auth now gets 401, and that a signed-out browser can't open a file in art-outputs.
```

This also makes the `art-outputs` bucket private, since it holds customer artwork. Any public links to old outputs that were already shared outside the app will stop working.

---

## Prompt 1c: Follow-ups from 1b

```
Two follow-ups to the security work.

1. Confirm, by quoting the relevant lines, that:
   - the art-outputs INSERT and DELETE policies use (storage.foldername(name))[1] = auth.uid()::text
   - image validation checks the PNG or JPEG signature bytes, not only the data URL prefix
   - INTERNAL_FUNCTION_KEY and LOVABLE_CRON_SECRET don't appear in any migration file or in frontend code
   Fix anything that doesn't match.

2. Vectorize: you found the ".eps" download actually contains SVG. Fix art-vectorize so it asks Vectorizer.ai for real EPS (output.file_format = eps) and returns that, keeping the same { eps: base64 } response and .eps file name. Test it by vectorizing a PNG and checking the file starts with "%!PS-Adobe". Don't change anything else.

Leave the daily cleanup schedule for now; we'll schedule it from outside.
```

---

## Prompt 2: Database and storage

```
Build the data layer for Preflight. No UI yet.

Table preflight_jobs:
- id uuid primary key
- created_at timestamptz default now()
- source text: 'web' or 'slack'
- user_id uuid nullable (Art Engine user, for web runs)
- slack_user_id text nullable
- slack_user_name text nullable
- method text: 'screenprint', 'dtf', 'embroidery'
- size_preset text: 'box_4x4', 'wide_12', 'hat'
- target_width_in numeric nullable (optional final width entered by the Account Executive)
- target_height_in numeric nullable (optional final height)
- file_path text (storage path of the upload)
- file_name text
- status text: 'queued', 'running', 'done', 'error'
- verdict text nullable: 'pass', 'attention', 'fail', 'cannot_check'
- result jsonb nullable (shape is in preflight-spec.md "Result format")
- error text nullable

Add a check constraint so size_preset is valid for the method:
- box_4x4: all methods
- wide_12: screenprint and dtf only
- hat: embroidery and dtf

Private storage bucket preflight-uploads for originals, and preflight-results for preview and overlay images. Logged-in users can read their own web jobs. Backend functions use the service role.

Also add a generic tool_runs table (id, created_at, source, slack_user_id, tool, inputs jsonb, status, output_paths text[], error) so Slack runs of Clean & Redraw, Vectorize and Logo Remix are logged the same way.
```

---

## Prompt 3: Preflight page

Attach `sample-result.json` and `preflight-spec.md` to this prompt (Lovable didn't have the spec in prompt 2). Attach them again with prompt 4.

```
Add Preflight as a fourth tool card in Magic Art Engine, matching the existing tools' look.

Page layout:
1. File upload. Accept .ai .pdf .eps .svg .png .jpg .jpeg .psd. Show file name and a thumbnail where possible.
2. Method: three large selectable cards: Screen print, DTF, Embroidery.
3. Size: options depend on method.
   - Screen print: Up to 4 in x 4 in | Up to 12 in wide
   - DTF: Up to 4 in x 4 in | Up to 12 in wide | Hat: up to 4 in wide x 2.5 in high
   - Embroidery: Up to 4 in x 4 in | Hat: up to 4 in wide x 2.5 in high
   If the method changes and the current size isn't allowed, clear it.
4. Final size (optional): a small toggle Width / Height and a number field in inches. Helper text: "Leave blank to check the art at its own size. We never enlarge art unless you enter a size." Validate that it isn't bigger than the chosen size option's limit (for example 12 in wide, or 4 in x 2.5 in for hats); the server double-checks against the art's proportions and returns a clear error if it won't fit.
5. "Run preflight" button, disabled until file, method and size option are set.

On submit: upload to preflight-uploads at <user_id>/<job_id>/<file name> (the storage policy only lets users read their own folder), insert a preflight_jobs row (source 'web', status 'queued'), call a backend function preflight-run with the job id, and show a progress state until the job is done. Use realtime or polling on the job row. preflight-run must check that the caller owns the job (or is called with the x-internal-key header from prompt 1b).

For now preflight-run should wait 3 seconds and write the attached sample-result.json into the job (with job_id, method and size_preset replaced by the job's own), set verdict from it, and set status 'done'. Store it as-is, images included as data URIs. We'll replace that with the real service later. Keep the call to the service isolated in one function so it's a one-line swap.

Also prove the prompt 2 size constraint works: in a rolled-back transaction, try inserting embroidery + wide_12 and screenprint + hat, and confirm both are rejected.

Wording: say "Account Executive", never "rep". Don't use em dashes in UI text.
```

---

## Prompt 4: Results view

```
First, three small checks on the prompt 3 changes. Quote the policy lines:
- The new preflight_jobs INSERT policy allows only user_id = auth.uid(), source 'web', status 'queued', and result, verdict and error all null. Users still can't update or delete jobs.
- The new upload policy applies to preflight-uploads only (users must not be able to write to preflight-results), in their own folder.
- preflight-uploads has a 100 MB file size limit. preflight-run sets status 'running' when it starts and refuses a job that isn't 'queued', so a job can't be run twice.

Then build the Preflight results view from the job's result jsonb.

- Big verdict badge at the top: Pass (green), Needs attention (amber), Fail (red), Can't check (grey).
- The summary sentence under it.
- Final print size, e.g. Checked at 12.0 in x 7.2 in.
- Preview image, with a toggle for each overlay image in result.images (overlays are transparent PNGs laid over the preview).
- Checks list grouped Fail, then Attention, then Pass (pass collapsed by default). Each row: label, status, detail. If a check has a highlight, clicking it turns on that overlay.
- Fixes section: one button per fix. If fix.tool is 'vectorize' or 'clean_redraw', the button opens that Art Engine tool (/art-engine/vectorize or /art-engine/clean) with an image preloaded. Those tools only take JPG or PNG up to 10 MB, so preload the original upload if it's a JPG or PNG under 10 MB, otherwise the job's preview image. Pass it through router state or a short-lived signed URL; don't change how the tool pages work for normal uploads. Never run a fix automatically. If fix.pre_step is set, show it above the button. If fix.manual is true, show it as an instruction with a link to the SOP, not a button.
- A "Preflight history" list of the user's last 20 jobs on the Preflight page.

Handle verdict 'cannot_check' with the check's message front and centre (for example the AI file PDF compatibility message).

Also:
- result.images values are either PNG data URIs (the sample) or storage paths in preflight-results (after prompt 9). Show both: data URIs directly, paths through a 1-hour signed URL.
- Show result.sizing.note next to the print size.
- Status 'not_checked': show those checks greyed out at the bottom; they never count toward the verdict. Show result.skipped as a small note ("Not checked yet: Fine detail, Large solid areas").
- fixes[].pre_step, when set, appears as step 1 above the fix button.
- Don't show result.notes, result.review_context or the from_review flag.
- Use preflight-spec.md "Result format" for the field list.
```

---

## Prompt 5: Slack /art entry point

Do this after the Slack app is created from `slack-app-manifest.yaml` and you've added SLACK_BOT_TOKEN and SLACK_SIGNING_SECRET as secrets.

```
Add Slack support. Create a backend function slack-commands that receives the /art slash command.

Both Slack functions (slack-commands and slack-interactions) must have verify_jwt = false, because Slack can't send a sign-in token. The Slack signature check below is their only gate, so it must run before anything else.

- Verify every request with the Slack signing secret (v0 signature, reject if the timestamp is more than 5 minutes old).
- Slack requires a response within 3 seconds. Immediately call views.open with the trigger_id and respond 200 with an empty body. Do no other work first.
- The modal: title "Art tools", one radio input "What do you need?" with options Preflight, Clean & Redraw, Vectorize, Logo Remix. Set dispatch_action so choosing an option sends a block_actions event.

Create a second backend function slack-interactions for Slack's Interactivity URL. For now it handles block_actions from that radio: call views.update to swap in the form for the chosen tool (prompt 6). Verify the signature here too.
```

---

## Prompt 6: Slack forms

```
In slack-interactions, build the modal form for each tool using Slack Block Kit input blocks. Use a file_input element for uploads.

Preflight:
- File (file_input, 1 file, filetypes ai, pdf, eps, svg, png, jpg, jpeg, psd)
- Method (radio: Screen print, DTF, Embroidery, dispatch_action true)
- Size (radio). When method changes, views.update to show only the allowed sizes, same rules as the web page.
- Final width in inches (optional number_input, decimals allowed) and Final height in inches (optional). Hint: "Leave blank to check at the art's own size. Art is never enlarged unless you enter a size." If both are filled, use width.

Clean & Redraw (calls art-clean):
- Image (file_input, 1 file, filetypes png, jpg, jpeg). Required.
- Background (radio: White, Black, Grey; default White) -> backgroundColor "white" | "black" | "grey"
- Extra instructions (optional plain_text_input, multiline) -> extraInstructions

Vectorize (calls art-vectorize):
- Image (file_input, 1 file, filetypes png, jpg, jpeg). Required. Output is EPS.

Logo Remix (calls art-remix):
- Logo (file_input, 1 file, png, jpg, jpeg). Required. -> image
- Inspiration images (file_input, up to 2 files, png, jpg, jpeg). Optional. -> inspirationImages
- Business name (plain_text_input). Required. -> businessName
- Optional plain_text_inputs: Business type -> businessType, City -> city, Province -> province, Year established -> yearEstablished, Brand style notes (multiline) -> brandStyleNotes

Slack allows files bigger than the tools do, so on submit reject any image over 10 MB with an error on that field ("Images must be 10 MB or smaller").

Store the chosen tool in the view's private_metadata. Required fields must be required in the modal. Submit button text: "Run".
```

---

## Prompt 7: Slack submit and results by DM

```
Handle view_submission in slack-interactions.

1. Validate. If something's wrong, respond with response_action "errors" pointing at the field. Otherwise respond 200 immediately and do the rest in the background (EdgeRuntime.waitUntil).
2. Download the uploaded files with the bot token (files.info, then url_private_download with Authorization: Bearer). Preflight files go to preflight-uploads at slack/<slack_user_id>/<job_id>/<file name>, with a preflight_jobs row (source 'slack', user_id null, slack_user_id, slack_user_name, status 'queued') created by the backend. For the other tools, keep the files in memory; they're passed as base64 data URLs like the web pages do.
3. Run the tool by calling the same backend functions the web page uses (art-clean, art-vectorize, art-remix, preflight-run) server to server, with the x-internal-key header from prompt 1b. Build the same request body the page builds:
   - Each image as a data URL with its mimeType.
   - Logo Remix: do what the page does first. Shrink each file to 1400 px on the longest side and re-save as JPEG. The first file is image, files 2 and 3 are inspirationImages.
   AI use comes out of the Lovable workspace balance and Vectorize out of the Vectorizer.ai account, same as the web. Save outputs with saveArtOutput's logic under the user id in secret ART_ENGINE_SERVICE_USER_ID (Matt's account), so they appear in Recent files. Log every run in tool_runs with slack_user_id and slack_user_name. If a tool returns 402, DM "The Art Engine has hit its AI usage limit. Let Matt know."
4. Open a DM with the user (conversations.open) and post:
   - Preflight: verdict with emoji (pass ✅, attention ⚠️, fail ❌, can't check ⏸), the summary, the fail and attention checks as a short list, final print size, and the preview with overlays attached as images. Add buttons for each fix whose tool is vectorize or clean_redraw ("Vectorize this", "Clean & Redraw this"). For manual fixes, use the same wording as the web results view: send this file to management for rework.
   - Clean & Redraw / Vectorize / Logo Remix: the output files attached, plus a one-line note. Vectorize returns EPS; attach it as a .eps file.
   Upload files with files.getUploadURLExternal then files.completeUploadExternal into the DM channel. Don't use the deprecated files.upload.
5. Post a short "Working on it…" DM as soon as the job starts so the user knows it was received.
6. On any error, DM a plain-language message and log the error on the job row.

Handle the fix buttons from the DM: clicking "Vectorize this" or "Clean & Redraw this" runs that tool on the file from the preflight job (the original if it's a JPG or PNG under 10 MB, otherwise the job's preview image) and DMs the result. Clean & Redraw from a button uses a white background and no extra instructions.
```

---

## Prompt 8: Slack hardening

```
Review the Slack functions for:
- Signature verification on every request, including button clicks.
- Ignoring Slack retries (X-Slack-Retry-Num header) so jobs don't run twice.
- Timeouts: if a tool takes longer than the function limit, move the work to a queued job processed by a separate function.
- No secrets in logs.
Fix anything missing and tell me what you changed.
```

---

## Prompt 9: Connect the real preflight service (later)

I'll give you the service URL and key when it's ready.

```
Replace the sample result in preflight-run with a call to the external preflight service.

POST {PREFLIGHT_SERVICE_URL}/preflight with header Authorization: Bearer {PREFLIGHT_SERVICE_KEY}
Body: { job_id, method, size_preset, file_url, file_name, target_width_in, target_height_in } where file_url is a 15-minute signed URL to the upload and the two sizes are null unless entered. A 400 response means the input was rejected (for example the entered size doesn't fit the size option): show its "detail" message to the user as-is.
The service returns the result JSON (same shape as the sample). result.images is a map of name to PNG data URI ("data:image/png;base64,..."): "preview" plus one "overlay_<check>" per highlighted check. Decode each, upload to preflight-results/<job_id>/<name>.png, and replace the data URI with the storage path before saving the result. Then set status 'done'. On error set status 'error' with the message.

Also handle these fields the service returns:
- check status "not_checked": show it greyed out at the bottom, never counted toward the verdict.
- result.skipped: list of check labels not yet checked; show as a small note.
- result.sizing.note: show it under the verdict next to the print size (it explains whether the size was entered, the art's own size, or reduced to fit).
- fixes[].pre_step: if present, show it as the first step before the button (for example "Export a high-resolution PNG of the pattern area, then Vectorize").

Add both values as secrets. Timeout after 60 seconds for the /preflight call. The whole run (service call, visual review from prompt 10, apply-review and saving images) must finish inside the Slack worker's 130-second limit and the platform's 150-second limit for web runs.

Memory: functions have 256 MB. Never load the uploaded original into memory here; the service downloads it itself from the signed URL. For Slack Preflight uploads (up to 100 MB), stream the Slack download straight into preflight-uploads instead of buffering it. Decode result images one at a time and upload each before decoding the next.
```

## Prompt 10: Visual review with Lovable AI

Run this after prompt 9 works. The service does the measured checks; Lovable AI does the judgement calls (photo-like detail, gradients in raster art, small text, embroidery fine detail) and writes the summary. The service still turns those answers into pass, attention or fail using the rules file, so no thresholds live in Lovable.

```
Add a visual review step to preflight-run, between the call to /preflight and saving the result. Web and Slack runs both go through it.

1. When the /preflight result has review.done = false and review.request is present:
   - Call Lovable AI (the built-in AI gateway) with a vision-capable model. Use review.request.system as the system message. The user message is the image in result.images.review (a PNG data URI, the art on grey so white ink shows) followed by the text review.request.prompt.
   - Get structured output that matches review.request.schema exactly (use tool calling with that schema as the parameters). Keep the field names as they are.
   - POST {PREFLIGHT_SERVICE_URL}/preflight/apply-review with the same Authorization header and body { result, review, reviewer: "lovable-ai" }. Send result without its images map to keep the request small.
   - The response is the final result. Put back the original images map, minus "review", then carry on with the image upload and save from prompt 9.
2. If the AI call or apply-review fails or times out (40 seconds for the AI call, 15 for apply-review, so the whole run stays under the 130-second worker limit), keep the original result, remove images.review, log the error, and save it anyway. The measured checks are still valid; the review checks stay "not_checked" and the summary is the plain fallback.
3. When review.done = true already, skip all of this.
4. Never upload images.review to storage and never show it to the user.
5. On the results page and in the Slack DM, add a small line under the summary: "Visual review: Lovable AI" when review.by is "lovable-ai", "Visual review: Claude" when it is "claude", and "Visual review: not run" when review.done is false.
6. Log each review call's token usage so we can see what it costs per preflight.
```

---

## Prompt 11: Show the marked preview (pink = fail, amber = needs attention)

```
The Preflight service now returns one more image: result.images.marked. It is the preview with every highlight already drawn on it, pink for Fail and amber for Needs attention. It is only present when at least one check has a highlight. Each overlay_<check> image is also coloured the same way now, and checks that pass no longer have a highlight.

1. Storage: save "marked" like the other images (decode the data URI, upload to preflight-results/<job_id>/marked.png, replace with the path). No change if your code already loops over every key in result.images.
2. Web results: show "marked" as the main image when it exists, with a toggle to see the plain "preview". Keep the per-check overlay toggles. Add a small legend under the image: a pink swatch "Fail" and an amber swatch "Needs attention". Large areas (texture) are drawn as pink diagonal stripes.
3. Slack: post "marked" (or "preview" when there is no "marked") as the single image, captioned "Preview with problem areas highlighted. Pink = fail, amber = needs attention." Do not attach the separate overlay PNGs to Slack.
```

---

## Prompt 12: Tidy-ups and the 14-day cleanup

```
Three small changes. Don't change anything else.

1. "Not checked yet" shows some items twice (for example "Large dense areas, Large dense areas"). The service sends each check once in result.checks and lists the skipped ones in result.skipped. Build the list from one of them only (result.skipped), and de-duplicate it, in both the web results view and the Slack DM.

2. In the web results legend, remove the line "Large areas (texture) are drawn as pink diagonal stripes." Texture no longer has a highlight. Keep the pink "Fail" and amber "Needs attention" swatches.

3. art-cleanup: make it permanently delete everything older than 14 days, including anything already marked deleted or in a trash state:
   - art-outputs: the storage files and their recent_files rows
   - preflight-uploads and preflight-results: the stored files for preflight jobs. Keep the preflight_jobs row (verdict and result JSON) so the history stays, but remove the image paths from it so nothing points at a deleted file.
   - Keep tool_runs rows.
   Return a JSON summary: { deleted_files, deleted_rows }.
   It must still only run with the x-internal-key header (401 otherwise), and verify_jwt must be false for art-cleanup so Google Cloud Scheduler can call it with just that header. Don't add a pg_cron schedule; it's scheduled from Google Cloud.
   Reply with the exact function URL.
```

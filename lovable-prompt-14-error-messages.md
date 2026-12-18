# Lovable prompt 14: Clear error messages when Preflight can't finish

Paste everything below the line into the Lovable project that runs Preflight and Slack /art.

---

When the preflight service doesn't return a result, the web page currently shows "service unavailable" and Slack shows "there was an error". Account Executives can't tell whether the problem is their file or our server. Please replace those with clear messages, on the web Preflight page and in the Slack /art results DM.

**1. Map each failure to a message.** Use the HTTP status from the preflight service call (or the lack of one):

| What happened | Message to show |
|---|---|
| 400 with a `detail` from the service | Show the service's `detail` text as-is. It's already written for the Account Executive (for example "That size option isn't available for this method."). |
| 413 | "This file is over 100 MB, which is too large for Preflight. Export a smaller version (a PDF or a PNG at the print size) and try again." |
| 401, or 500 whose detail mentions PREFLIGHT_SERVICE_KEY | "Preflight isn't connected properly right now. Please let Matt know." Also log the full error server-side. |
| 502, 503, 504, a timeout, or a network error | "Preflight couldn't finish checking this file. This is a problem on our end, not with your file. Try again in a minute. If it fails again, send the file to management." |
| Anything else | "Something went wrong checking this file. Try again, and if it keeps happening, send the file to management." |

Always include the file name in the message, e.g. **treaty oak revival.png**: then the message.

**2. Retry once automatically** on 502, 503, 504 and network errors (not on 400, 401 or 413). Wait 5 seconds, then retry. The service restarts itself after a crash, so a second try often works. Only show the message above if the retry also fails. While retrying, keep showing the normal "Working on it" state.

**3. Timeout.** Allow the preflight call up to 190 seconds before giving up (the service itself stops at 180 seconds). Large files with the AI review can take 30 to 60 seconds, so don't time out earlier.

**4. Slack.** In the /art results DM, send the same message instead of "there was an error". Keep it to one short message from Art Tools, with the file name in bold.

**5. Log it.** For every failure, log server-side: the time, the file name, method, size option, the HTTP status (or "timeout" / "network"), and the first 300 characters of the service's response. Never log the service key or the file's signed link.

**6. Don't change anything else.** Results, highlights, fix buttons and the customer wording stay as they are.

**To test:**
- Upload a file larger than 100 MB: you should see the 413 message.
- Temporarily point the service URL at a path that doesn't exist (or use an invalid key in a test copy) to check the other messages, then put it back.
- A normal file such as treaty oak revival.png (embroidery, Up to 4" x 4") should still return a result, in about 20 to 30 seconds.

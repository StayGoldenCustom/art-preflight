# Send folder watch alerts from Art Tools (one-time setup)

The folder watch posts its alerts through a Slack incoming webhook on the Art Tools app, so they arrive as a DM from Art Tools and notify you. About 5 minutes.

## 1. Create the webhook

1. Go to https://api.slack.com/apps and open **Art Tools**.
2. In the left menu, choose **Incoming Webhooks** and switch **Activate Incoming Webhooks** on.
3. At the bottom, click **Add New Webhook to Workspace** (some versions say "Add New Webhook").
4. Slack asks where Art Tools should post. Choose **Art Tools** under Direct Messages if it's listed (that's your DM with the app). If it isn't listed, choose your own name.
   - If neither works, make a private channel such as `#preflight-alerts`, pick that, and set the channel's notifications to **All new messages**.
5. Click **Allow**. Slack may ask you to reinstall the app because its permissions changed. That's fine: `/art` keeps working.
6. Copy the **Webhook URL**. It starts with `https://hooks.slack.com/services/`.

Treat this link like a password: anyone who has it can post as Art Tools. Don't paste it into chat, Slack or GitHub.

## 2. Save it on this PC

Open PowerShell and run this, pasting your link between the quotes:

```powershell
Set-Content -Path "C:\Users\Matt\Claude Code\Main Golden PC\Art Preflight\watch\slack_webhook.txt" -Value "PASTE-THE-LINK-HERE" -NoNewline -Encoding ascii
```

The file is excluded from git, so it never goes to GitHub.

## 3. Test it

```powershell
python "C:\Users\Matt\Claude Code\Main Golden PC\Art Preflight\watch\watch_folders.py" --test-slack
```

It prints `sent`, and a test message arrives from Art Tools with a notification. If it prints `not sent`, the reason is in `watch\watch.log`.

From then on, the 8:30 and 12:00 weekday runs send alerts from Art Tools automatically. Alerts that couldn't be sent stay queued and go out on the next run.

# Scheduling

[← Back to the README](../README.md)

Steam's day ends at midnight Pacific Time. Data usually appears a few hours later, so run the job once a few hours after that and again later as a fallback. The times below are in your computer's time zone; change them to suit. Running more often is safe: each message is only sent once.

## macOS (launchd)

macOS's own scheduler. Unlike cron, if the Mac was asleep at a scheduled time, it runs the job once it wakes up.

**Keep the project out of Desktop, Documents and Downloads.** macOS blocks background jobs from reading those folders, so the job would fail (exit code 126). A folder like `~/Developer/mr-crab` works.

Save this as `~/Library/LaunchAgents/local.mr-crab.plist`, with your project's full path:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>local.mr-crab</string>
  <key>ProgramArguments</key>
  <array><string>/bin/bash</string><string>/Users/you/Developer/mr-crab/run.sh</string></array>
  <key>StartCalendarInterval</key>
  <array>
    <dict><key>Hour</key><integer>14</integer><key>Minute</key><integer>0</integer></dict>
    <dict><key>Hour</key><integer>20</integer><key>Minute</key><integer>0</integer></dict>
  </array>
</dict>
</plist>
```

Then turn it on:

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.mr-crab.plist
```

To run it right away (to check it works): `launchctl kickstart gui/$(id -u)/local.mr-crab`. To turn it off: `launchctl bootout gui/$(id -u)/local.mr-crab`.

## Linux (cron)

```bash
chmod +x run.sh
crontab -e
# add:
0 14,20 * * * /full/path/to/mr-crab/run.sh
```

## Logs

`run.sh` runs the report from the project folder. Its log goes to `logs/report.log`, with a timestamp on each line; at 100 KB it's moved to `report.log.1` (and the one before to `.2`), so the logs never take more than about 300 KB. Anything else printed (normally nothing) is in `logs/last-run.txt`. The computer has to be on at those times; for something always-on, the same folder runs as-is on a small Linux VPS.

## Windows (Task Scheduler)

In Command Prompt, create one task per run time (change the path to your folder):

```bat
schtasks /Create /TN "Mr Crab 14h" /SC DAILY /ST 14:00 /TR "cmd /c cd /d C:\path\to\mr-crab && .venv\Scripts\python.exe -X utf8 -m mr_crab --log logs\report.log"
schtasks /Create /TN "Mr Crab 20h" /SC DAILY /ST 20:00 /TR "cmd /c cd /d C:\path\to\mr-crab && .venv\Scripts\python.exe -X utf8 -m mr_crab --log logs\report.log"
```

Each run writes its log to `logs\report.log`, kept to about 300 KB in all (see above). To check a task works right away:

```bat
schtasks /Run /TN "Mr Crab 14h"
```

The computer has to be on, and by default you have to be logged in. To change that, open **Task Scheduler**, find the task under **Task Scheduler Library**, and in its **Properties**:

- **General** → *Run whether user is logged on or not*.
- **Conditions** → *Wake the computer to run this task*.
- **Settings** → *Run task as soon as possible after a scheduled start is missed*.

To remove a task: `schtasks /Delete /TN "Mr Crab 14h"`.

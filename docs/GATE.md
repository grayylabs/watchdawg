# A push that nobody reviewed

With Watchdawg in your project (`install.py`), do this once:

```
cp .agents/skills/watchdawg-review/scripts/watchdawg.py .git/hooks/
printf '%s\n' '#!/bin/sh' 'exec python3 "$(dirname "$0")/watchdawg.py" gate --push' > .git/hooks/pre-push
chmod +x .git/hooks/pre-push
```

Before every push git then asks whether exactly the commits that are being sent were reviewed. It uses a copy of the program, because the one in your project may come from a branch that you have only just checked out. `git push --no-verify` goes past it. It needs the notes of the review on your computer, so it doesn't work on a server.

## What the gate checks

| Rule | How it is checked |
|---|---|
| The verdict belongs to one version | `gate` compares the files with what was reviewed |
| Every changed line was read | `brief` puts all of them into the task, with a code after every piece. `cover` counts only the pieces whose code came back, and lists the rest. Of a line with more than 4,000 characters the reader gets the beginning, and the report has to name that file |
| No case, no finding | `gate` refuses a finding that has no case or doesn't say how it was shown |
| A repair is new code | repaired lines count as unread until somebody has read them again |
| An accepted risk ends | `gate` stops when its date has passed |
| A change can't vouch for itself | decisions count only if they were there before the change, and the program takes its own notes only if it wrote them here |

A code that came back shows that a piece was opened, not that it was understood.

# Improve a working method

A method checks the work even if two people prefer opposite answers. A choice for one person belongs in [memory](memory.md). Follow its privacy and permission rules. No background worker or automatic edit to the skill is required.

Only if the user asks for ongoing method improvement in a scope, explain the stored checks and obtain permission. Run from the skill directory.

```sh
m=./scripts/memory.py
python3 -I -S -B "$m" personal improve ticket-design on --confirmed
```

Use active checks during ordinary recall. After a failure, repair the work first. Only propose a check with a verified miss or direct correction. Keep case labels neutral. Record the test and evidence without personal details.

```sh
python3 -I -S -B "$m" personal propose ticket-design cut-line first-run --verified <<'JSON'
{"value":"Read each ticket after separating it from the page.","evidence":"The time was only visible on the shared heading."}
JSON
```

On a new job finish the normal draft with its ordinary checks first. Then inspect `pending ticket-design`. If you already saw the pending check before drafting, fix the work but defer the trial. Compare the draft, repair and a separate control where a change would be harmful.

```sh
python3 -I -S -B "$m" personal pending ticket-design
python3 -I -S -B "$m" personal trial ticket-design cut-line second-run wall-board --verified <<'JSON'
{"baseline_passed":true,"caught_miss":true,"fixed":true,"control_passed":true}
JSON
```

Replace these illustrative results with observed outcomes. All four must be verified for promotion. The ordinary checks passed, the new check caught an independently established miss, the repair worked, and the contrasting case still passed. Leave unknown outcomes pending. Never invent or relabel repeats as fresh cases.

A broken control discards the candidate or rolls back an active check. Two inconclusive trials retire a candidate. `undo ticket-design cut-line --confirmed` reverses a proposal or restores a prior check when requested. `improve ticket-design off --confirmed` deletes methods in that scope. Use the same command prefix ending in `personal`. Verify with recall and report any persistent changes.

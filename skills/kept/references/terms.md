# Personal shorthand

“Make it beautiful” can mean showing scale in one project and making a price legible in another. Compare what the person kept and rejected. Ask about a specific tradeoff only if it will change the work. A favorable response can approve this version without approving a future rule. A natural “yes, do that across this series” can confirm both.

Use the [private memory rules](memory.md). For a confirmed definition, translate the person's words into an action, its stopping point and one question for a future miss. Do this for them. Never store a command.

```sh
m=./scripts/memory.py
python3 -I -S -B "$m" personal define archive-pages opening-image --confirmed <<'JSON'
{"phrases":["make it beautiful"],"value":"Lead with a room view of the print.","stop":"The title and price fit on the first phone screen.","question":"Should this one show scale or texture first?","evidence":"Confirmed the room view for this series"}
JSON
python3 -I -S -B "$m" personal recall archive-pages --context --why --match <<'JSON'
{"text":"Make it beautiful and keep the price."}
JSON
```

Send only a short authorized excerpt. It is not stored by matching. Use a specific scope. For quantities, supply both a whole-number `minimum` and `unit` in the definition. On lookup, use `--available readers=3` for a known capacity. Report actual completed work and any shortfall. A phrase grants no permission to spend, change limits or involve others.

- `inspect` means read the sentence for a fresh count, quote or negation. “One pass today” overrides an old minimum of three. “The last three passes missed it” describes a failure. Check language, spelling, and audience yourself.
- `check-context` means try the action only if it fits. `limited` or `check-capacity` means verify real capacity first.
- If the person reports a mismatch, run `python3 -I -S -B "$m" personal miss archive-pages opening-image --reported`. A suspended rule can suggest a question with `ask`. Skip it if the user already supplied the missing direction.
- Use `define` with `--confirmed --replace` for a confirmed revision. Use `forget` to remove it on request.

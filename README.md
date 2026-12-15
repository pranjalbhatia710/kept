![Kept · a night bus waiting at the print fair](kept.svg)

# Kept

Kept stops your AI from undoing the parts you already liked. It helps an assistant revise from the feedback you already give. Say “make it shorter” after mentioning the last bus, and the new notice should still tell people how to get home.

**[Download Kept](https://github.com/pranjalbhatia710/kept/releases/latest/download/Kept.zip)** · [Get the interactive guide](https://github.com/pranjalbhatia710/kept/releases/latest/download/Start.html)

## Any chat

Copy this above your request. In a new conversation, add your previous draft and the comment that matters.

```text
Use this conversation and my edits to see what worked and what still
gets in the way. Keep the parts I chose. Let today’s request take
priority. If I repeat myself, try a different fix. Make a useful first
pass and check it. Ask one specific question only if the answer would
change the result.
```

No installation needed. The prompt uses what the chat can see.

## Codex and Claude Code

Unzip **Kept** and open **Start.html**. Choose your app, copy the setup message and paste it in that app with the unzipped folder open. This works without a terminal. Start a new session in your project and select or paste a draft. The guide also includes a complete example you can copy.

| App | Try it on an existing draft | Or install from the unzipped folder |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `$kept Make this shorter.` | `python3 install.py codex` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `/kept Make this shorter.` | `python3 install.py claude` |

Use `python3 install.py both` for both apps. No packages or separate model key required. [Graphify](NOTICE), an optional project index Kept can read, is not needed either.

<details>
<summary>Project-only, manual setup and removal</summary>

The installer copies the [skill folder](skills/kept) under `~/.agents/skills/` for Codex or `~/.claude/skills/` for Claude Code. You can copy that folder by hand. Leave existing edits intact. If a copy differs, compare it before replacing anything.

For one project, append `--project "/path/to/project"` to the command. Add `--dry-run` to preview the destination. On Windows use `py` for `python3`. If the skill is missing, restart the app and check the destination for `kept/SKILL.md`.

To uninstall, remove only the `kept` folder you added to each skills directory. Removing a skill leaves saved choices intact.

</details>

<details>
<summary>Memory is optional</summary>

Installing Kept imports no conversations. Corrections apply to the current work. For a lasting choice, try “Remember for event notices that the closing time comes first.” You can also ask “What did you save for event notices?” or “Forget the closing-time rule.”

The optional [local tools](skills/kept/references/memory.md) need Python 3.11+ on macOS or Linux. They store short notes in plain text under `~/.local/state/kept/`. Both apps can use that store on the same account. The assistant must invoke the tools with permission. Nothing runs in the background. Anything shown to a hosted assistant is visible in that session. Your chat app has its own data settings.

</details>

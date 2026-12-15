![Kept · a night bus waiting at the print fair](kept.svg)

# Kept

You asked for a shorter notice. The last bus still matters.

Kept helps an assistant revise from feedback you already give. If you put a hand back into a photograph so customers can judge size, the next photo might use an ordinary pencil for scale. You can try it in any chat. In Codex and Claude Code, you can also let it carry feedback between sessions in a folder you choose.

**[Download Kept](https://github.com/pranjalbhatia710/kept/releases/latest/download/Kept.zip)** · [Get the interactive guide](https://github.com/pranjalbhatia710/kept/releases/latest/download/Start.html) · [See the test and its failures](https://github.com/pranjalbhatia710/kept/tree/main/tests)

## Any chat

Paste this above your request.

```text
Use this conversation and my edits to see what worked and what still gets in the way. Keep what I chose. When I correct something, carry the reason into similar work. Today’s request wins. If I repeat myself, try a different fix. Make a useful first pass and check it. Ask one specific question only if the answer would change the result. If I say “Kept handoff”, give me up to three short, non-sensitive examples of what I chose and when, ready to paste into another chat.
```

The prompt uses what the chat can see. For a new chat, ask for **Kept handoff** in the old one, review the examples and paste them alongside the prompt. There is no automatic connection between ordinary chats.

## Codex and Claude Code

Unzip **Kept**, open **Start.html**, choose your app and copy the setup message. Paste it into the app with the unzipped folder open. Choose **Just the skill** to work with the current conversation or **Learn in one folder** to remember corrections. No extra model key, packages or [Graphify](NOTICE) index needed.

Prefer Terminal? Run one command from the unzipped folder.

| App | Just the skill | Try on an existing draft |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `python3 install.py codex` | `$kept Make this shorter.` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `python3 install.py claude` | `/kept Make this shorter.` |

### Learn in one folder · experimental

Choose a private, non-sensitive folder you use alone. Requires Python 3.11+ on macOS or Linux. Replace the path with that folder. Use `codex` or `claude` instead of `both` to enable only one app.

```sh
python3 install.py both --learn "/path/to/your/project"
```

1. Review both [Codex hooks](https://learn.chatgpt.com/docs/hooks) in **Settings → Hooks** or `/hooks` and trust them if appropriate. In [Claude Code](https://code.claude.com/docs/en/hooks#userpromptsubmit), restart in a trusted project and check `/hooks`. Start a new session in the **exact folder**, including when you switch apps.
2. Work as usual. For a quick check, say “I prefer short answers.” In a new session ask “Explain how a compass works.” Then send **Kept show** to check for `reply/length`. Use **Kept forget reply/length** to remove the test preference.
3. **Kept pause** stops collection and recall. **Kept resume** restarts both. **Kept off** clears automatic notes and disables learning for this folder in both apps. [All controls and limits](skills/kept/references/learning.md).

**Privacy.** Hooks are registered for the user account and check the working directory on each event. Only enabled folders learn. The helper imports no transcripts and makes no network calls. It saves up to 16 filtered feedback excerpts of up to 160 characters each, 64 structured observations and matching fingerprints in local plaintext under `~/.local/state/kept-learning/`. Evidence expires after 60 days on the next access. Filters can miss sensitive details. Enabled apps on the same account share this folder's notes. The host model sees selected context and may need permission to read excerpts.

**Where it falls short.** Kept can miss a correction or retrieve an irrelevant one. On a small synthetic test both models made better choices with all six prior messages than with Kept alone. Keep the conversation when you can. [Read the results](https://github.com/pranjalbhatia710/kept/blob/main/tests/README.md).

## Same brief, different feedback

![Three posters for an owl workshop. The middle version uses the largest type for 7 PM.](posters.svg)

Three fresh assistants got the same workshop details and the same request to make the poster more beautiful. After feedback about missing the time, the hour became the biggest type. All three drew large owls. [See the exact setup and limitations](https://github.com/pranjalbhatia710/kept/tree/main/tests#one-open-ended-example).

<details>
<summary>Manual setup, updates and removal</summary>

The installer copies the [skill](skills/kept) into `~/.agents/skills/` for Codex or `~/.claude/skills/` for Claude Code by default. For both apps, use `python3 install.py both`. You can copy the skill by hand. On Windows use `py` for `python3` for a skill-only install. For a project-only copy, append `--project "/path/to/project"` to a skill-only command. Use `--dry-run` to preview changes.

The installer refuses to overwrite a different copy. Compare it and move the old `kept` folder outside the skills directory as a backup before updating. The installer leaves manually saved [explicit notes](skills/kept/references/memory.md) in their separate store under `~/.local/state/kept/`.

To remove learning, first send **Kept off** in each enabled folder or run the installed helper’s `erase` command there. From the unzipped folder run `python3 install.py both --unhook` to remove the hook registrations. That command alone keeps earlier permissions and data. Remove only the `kept` skill folders you installed. Your host app manages its own conversation history and memory.

</details>

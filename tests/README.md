# Can the same words lead to two different answers?

Ten fictional projects each have two people. Each person gives three rounds of feedback. Two are distractions. Both people then ask exactly the same new question, but their earlier choices support opposite answers. A system that always gives both people the same answer scores exactly 10/20.

| Information supplied | Astra 6.3 correct | Both people right | Terra 6.1 correct | Both people right |
| --- | ---: | ---: | ---: | ---: |
| Kept folder hints with successful reads | 17/20 | 7/10 | 15/20 | 5/10 |
| All six prior user messages | 20/20 | 10/10 | 20/20 | 10/10 |

**Use the conversation when you have it.** Kept helps carry selected feedback across a gap. We have no evidence it beats native memory. [ChatGPT can use earlier conversations](https://help.openai.com/en/articles/8590148-memory-in-chatgpt) and [Claude Code can keep project notes](https://code.claude.com/docs/en/memory). Neither product's memory service participated in this test.

## What failed

- The first attempt reduced feedback to a list of familiar choices. Both readers scored 11/20. We lost reasons outside that list.
- Linking short excerpts to a previous task still missed most analogies. On a separate ten-pair set at `e5cdca5`, only two requests got a hint. The readers got 12/20 and 13/20. Some correct guesses came with no evidence. We separated reading a new request from learning a rule, and let a question carry a correction.
- In the final [unseen set](benchmark.json), 18 requests got some context. Both readers missed the Spanish cycling example. The learner retrieved snack preferences and missed the group's choice about regrouping. One reader also favored the median despite evidence for the mean. A useful clue can still lose to a model's default.

These were different sets. The scores cannot establish a before-and-after gain. The evaluation measures selection between two written answers. It says little about producing a finished design, long-term satisfaction or how well a model handles tools without help.

## Reproduce it

An independent agent wrote the final synthetic cases. The learner was frozen before the cases were opened for scoring. We shuffled the two people separately per project with seed 5371. Each model saw each side in a separate fresh context per condition. Readers chose the most helpful answer in order, without the key. Each reader saw ten independent items at once. We used GPT-6.3 Astra at low effort and GPT-6.1 Terra at medium effort. This was one small run with two related models.

The main test used the actual local helper in a temporary home per person, replaying user events. Readers were instructed to run the permitted local reads. The portable replay includes their corresponding tool data inline and removes the local command and identifiers. We checked that all four packets match after this substitution.

From a source checkout on macOS or Linux with Python 3.11 or later, run

```sh
python3 -ISB tests/test_learning.py
python3 -ISB tests/replay.py
python3 -ISB tests/replay.py --packets /tmp/kept-new-packets
```

The replay regenerates hints and rescores the recorded answers. It makes no model calls. For a new run, choose a fresh directory and give each file to a separate clean chat without the other files or answer key. Ask for ten lowercase a/b choices in order, treating earlier text only as evidence of preference. Score each condition using `python3 -ISB tests/replay.py --score NORTH SOUTH`, replacing the last two arguments with the two answer strings.

The [Codex](https://learn.chatgpt.com/docs/hooks) and [Claude Code](https://code.claude.com/docs/en/hooks#userpromptsubmit) integrations use UserPromptSubmit and Stop. We checked hook discovery and removal in isolated host profiles and replayed synthetic events through the registered commands. Live hosted sessions and native memory comparisons remain untested.

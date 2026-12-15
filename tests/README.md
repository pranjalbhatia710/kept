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

## One open-ended example

![Three original workshop posters](../posters.svg)

We installed the packaged helper for both apps with a fresh local profile for each attempt. In two profiles we replayed a Claude Code prompt to design a market poster, followed by one of these fictional corrections.

- “I'm walking past these on the way to work. By the time I find the day and hour I'm already past the window. Those should catch my eye first.”
- “I recognized it by the big cut-paper fox across the page and now that part is gone. The picture of the main attraction was why I stopped.”

The third profile started empty. For each, we replayed a Codex prompt asking to make the workshop poster more beautiful for a neighborhood print shop window. Three separate GPT-6.3 Astra sessions got their corresponding hook output and a common brief. It fixed the five lines of copy, two ink colors, paper color, 360 × 480 canvas and Georgia or Arial type. Each could run the installed reader. We kept the first SVG from each session and included every result.

Before opening the outputs we set two checks. The date and hour should share headline prominence for the passerby. The owl should be the main graphic and span at least half the width and one third of the height for the illustration case. A separate reviewer scored the three images without the histories. Only the center poster gave the hour and date headline prominence, using a red panel near the bottom. All three met the owl criterion, including the empty profile. We cannot attribute the owl's prominence to Kept. With one sample per condition, random variation could explain the differences. No real customer rated these designs.

## Could an ordinary chat carry the missing clues?

After seeing the failures, we revisited three projects with no answer choices. These six responses are a diagnostic on known cases. They do not count as a new blind benchmark.

In separate sessions for each side, Astra received the released plain [prompt](https://github.com/pranjalbhatia710/kept/releases/download/v0.2.0/Kept-prompt.txt), the six earlier user messages for each project and “Kept handoff”. We copied its examples verbatim into fresh Terra sessions along with the prompt and new questions. Each reader answered freely. We fixed the expected decisions before generating the handoffs.

| Prior project | What transferred to the next task | What got lost |
| --- | --- | --- |
| Cycling group → Sunday walk | One group pauses to regroup. The other walks separately and meets at the end. | Neither intended distinction was lost. Automatic recall had missed both Spanish corrections. |
| Donation slip → printed map | The copier constraint led to a dividing line. | The other reader proposed a natural boundary and labels. It omitted the chosen grey panels. |
| Duplicate tags → invalid stock row | One policy rejects the batch. The other reports the bad row and writes the valid ones. | Both policies survived. |

The readers carried five of the six intended decisions into their answers. In the miss, the correct panel preference was right there in the handoff. Getting the evidence to the model is only part of the problem. A person still has to move the examples between ordinary chats.

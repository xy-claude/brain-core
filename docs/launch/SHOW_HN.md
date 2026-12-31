# Show HN draft

**Title (80 chars max):**
Show HN: brain-core, local memory for Claude Code agents with a published eval

**URL:** https://github.com/xy-claude/brain-core

**Text (first comment, posted by the author right after submitting):**

Every session with a coding agent starts from zero: the project, last week's decision, the thing it got wrong on Tuesday, all explained again. The memory add-ons I tried put my notes in someone's cloud, exposed 20 to 40 tools the agent could not choose between, and none showed an eval.

brain-core is one local MCP server with five tools: `brain_session` (start/end), `brain_recall`, `brain_remember`, `brain_distill`, `brain_status`. Memory is markdown files you can open in Obsidian or grep, indexed by one SQLite FTS5 index. A changed fact gets a "⚠ Fact changed" banner with the old line kept, never deleted. Every recall result names its file and date. When nothing on disk holds most of what was asked, the reply says `weak_match` instead of returning its best guess.

It installs with one line: `curl … | bash -s -- --agent Atlas --user Alex` on macOS and Linux, or a PowerShell line (`irm … install.ps1`, then `-Agent Atlas -User Alex`) on Windows. `uv tool install brain-core-mcp` works too. `brain init` writes the agent folder: CLAUDE.md, rules, skills, four hooks, the vault. No API key is needed and the install takes about a minute.

Numbers. CI runs 28 recall tasks and 11 write scenarios on a synthetic vault; those are a regression test, not proof of recall. The real test is 143 questions on my own vault (seven months, about 3,200 records), each labelled with the record that answers it. A model wrote the questions and the labels by reading the records, and no person has checked them yet. Questions that reword the memory went from 13 of 75 to 51 of 75 between 0.4 and 0.5.1. Questions about things never saved are flagged 11 of 12 times. Median recall is about 105 ms on 0.23.2, with the vault now at about 7,200 records. A third of reworded questions still miss, and docs/EVALS.md shows every row, including the bad ones.

The result I did not expect: a small embedding model did not earn its place. I blended a local one into the keyword ranking and got 113 of 143 against 110, with a changed value coming back ahead of its replacement. What closed the gap was search keys: when the agent saves a memory it also saves the other words you might ask for it by. A stronger model (Qwen3-Embedding-0.6B) run as a second search beside keywords, joined by rank instead of blended by score, did help: on 147 held-out questions recall went from 98 to 115, and to 134 with a model judge reading the best 50. So keywords and keys are the default, and vectors (`--vectors`, macOS and Linux) and the judge are opt-in.

Since 0.6 it also writes mental models: short briefings (priorities, working style, decisions) built from the agent's own records, where every claim cites a file and line and a claim that cites nothing is dropped.

What it is not: not hosted, not multi-user. The 143 questions are one vault and one set of model-written questions, not a public benchmark. On a public set, LongMemEval-S, I ran the search half myself: brain-core is behind agentmemory's best run and gbrain, and docs/EVALS.md has the table. Mental models call the Anthropic API with your own key by default. The Windows installer is the newest path, and vector search does not run there yet.

MIT. I built it as the brain for my own assistant and use it every day. Happy to answer anything about the design, especially "five tools, not forty" and when local vectors are worth their memory.

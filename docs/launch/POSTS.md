# Launch posts (drafts; posted by the author from their own accounts)

## r/ClaudeAI

**Title:** I gave my Claude Code agent a memory that survives sessions: one local MCP, five tools, markdown you own (MIT)

Tired of re-explaining the project every session, I built brain-core: a local MCP server with five tools (`brain_session`, `brain_recall`, `brain_remember`, `brain_distill`, `brain_status`). Memory is markdown files indexed by SQLite. A changed fact gets a "⚠ Fact changed" banner and the old line stays. Every recall result names its file and date, and a question it has no record for comes back as `weak_match` instead of a guess. One-line install on macOS, Linux and Windows; `brain init` writes the whole agent folder (CLAUDE.md, rules, skills, hooks).

I scored it on 143 questions from my own seven-month vault. A model wrote the questions and labelled each with the record that answers it; no person has checked the labels yet. Questions that reword the memory: 51 of 75 found, up from 13. Things never saved: flagged 11 of 12 times. Median recall about 105 ms. The full table, misses included: https://github.com/xy-claude/brain-core/blob/main/docs/EVALS.md

The README opens with a GIF of the memory page, every memory a star. Repo: https://github.com/xy-claude/brain-core

Honest limits: a third of reworded questions still miss, it is one vault and one set of model-written questions, and it is single-user. Feedback on the "five tools instead of forty" design is what I want most.

## r/LocalLLaMA

**Title:** brain-core: local memory for coding agents. I measured where local vectors help and made them opt-in (MIT)

Same body as above, with the first sentence swapped for: "Everything stays on your machine by default: a markdown vault and one SQLite FTS5 index, plus an optional local embedding model for search by meaning."

Add after the numbers paragraph: "I expected vectors to win. Blending a small local embedding model into the keyword ranking scored 113 of 143 against 110 for keywords alone, a gain inside the noise. What closed the gap was search keys: the agent saves the other words you might ask for a memory by. A stronger model (Qwen3-Embedding-0.6B) run as a second search beside keywords, joined by rank instead of blended by score, did help: 98 to 115 of 147 held-out questions. So keywords and keys are the default and vectors are opt-in (`--vectors`, macOS and Linux, about 1.6 GB of memory while it answers)."

## X / Twitter (thread, 3 posts)

1/ Your coding agent forgets everything between sessions. I built brain-core to fix that: one local MCP, five tools, memory as markdown you can grep. One-line install. MIT.
[GIF]
https://github.com/xy-claude/brain-core

2/ Why five tools, not forty: an agent facing 40 endpoints picks the wrong one. brain_recall is one query over one index, capped at 6k tokens, and every result names its file and date. brain_remember reports what each store did, so a dead store is never silent.

3/ It is scored like software: 143 model-labelled questions on my own seven-month vault. Reworded questions found 51 of 75, up from 13. Local vectors are opt-in: on 147 held-out questions they took recall from 98 to 115. Every number, misses included, is in docs/EVALS.md.

## Anthropic Discord (#showcase or #mcp)

brain-core: a memory MCP for Claude Code. Five tools, local only, markdown vault, recall scored against model-labelled answers, one-line install. Would love feedback from people running long-lived agents: https://github.com/xy-claude/brain-core

## Awesome-list PR lines

- awesome-mcp-servers (Memory section): `- [xy-claude/brain-core](https://github.com/xy-claude/brain-core) 🐍 🏠 🍎 🪟 🐧 - Five-tool memory for coding agents: markdown vault, SQLite FTS5 recall with sources, optional local vectors, published eval, one-line install.`
- awesome-claude-code (Tooling / MCP): `- [brain-core](https://github.com/xy-claude/brain-core): Local memory that survives sessions: brain_session/recall/remember/distill/status, markdown you own, cron-written daily brief.`

## MCP registry entry (server.json fields)

- name: `io.github.xy-claude/brain-core`
- description: Memory for a Claude Code agent that survives the session: five tools, a markdown vault, all local.
- packages: pypi `brain-core-mcp`, command `brain serve <agent-dir>`

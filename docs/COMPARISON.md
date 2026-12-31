# How brain-core compares

Honest table, from each project's own README and docs. brain-core is 0.24.0. The brain-core, claude-mem and CLAUDE.md columns were checked on 31 December 2026. **The OpenMemory column was not: it still says what its docs said on 2 November 2026.** Mem0 took OpenMemory's code out of its repository [on 29 July 2026](https://github.com/mem0ai/mem0/commit/ea2ee0758635a9230bd60855c3fe339170f6cd18), and the docs page we read then is gone, so those rows can no longer be checked. Corrections welcome by PR.

| | brain-core | claude-mem | mem0 OpenMemory MCP (as of 2 November 2026) | plain CLAUDE.md |
|---|---|---|---|---|
| Runs | local | local; paid cloud sync is optional | local (Docker: Qdrant + API + UI) or hosted | local |
| MCP tools | 5 | 3 for search, plus saving a note, code navigation and others | 3–4 (add, search, list, delete) | none |
| Storage you can open and edit | markdown vault; SQLite is a rebuildable index of it | SQLite + web viewer | Qdrant vectors + Postgres | one markdown file |
| Search | keyword index (SQLite FTS5, bm25) over every record, plus search keys saved with each memory; about 105 ms on a 7,200-record vault (0.23.2) | a keyword and a semantic index, both in SQLite | vector search in Qdrant | none: the whole file is loaded |
| How memories get written | the agent calls `brain_remember`, every layer reports its status | hooks capture sessions automatically, a second agent turns them into short observations | the agent calls `add_memories` | you edit the file |
| Changed facts | `⚠ Fact changed` banner, old line kept and ranked below the new one | new observation (read 2 November 2026; the README does not say) | overwritten or added | you edit the file |
| A search that finds nothing good | the reply says `weak_match`; the agent retries and teaches the memory the question | not documented | not documented | n/a |
| Session start/end | one tool call each, cron-written daily brief | automatic context injection at the start, a summary at the end | none | none |
| Source capture (URLs, PDFs, repos) | `brain_distill` into an immutable `raw/` folder | not documented for URLs and PDFs; `/learn-codebase` reads a repo | no | no |
| Scaffolds the agent (rules, skills, hooks) | `brain init`, 33 files | its own plugin, hooks and skills; suggests rules from how you work | no | no |
| Vector search | optional: local vectors (`--vectors`, Qwen3-Embedding-0.6B), a second search beside the keywords | yes, a semantic index in SQLite | Qdrant | none |
| Works for agents other than Claude Code | yes: `--for codex,cursor` and [others](../README.md#works-with), any local MCP client, and a Python library. The hooks are Claude Code only | yes: Codex, Cursor, OpenCode and others; any MCP client can search | any MCP client | Claude Code |
| Published eval | a regression set in CI; 143 questions on a real vault, labelled by a model; [LongMemEval-S](EVALS.md#longmemeval-s-a-public-set), search only, with every row | none in the README for claude-mem itself; one for its smaller OpenClaw plugin | none for OpenMemory. Mem0 publishes answer scores for its managed platform, a different product (its README, 31 December 2026) | no |
| First install | one line; about a minute, more with `--vectors` (torch and a 1.3 GB model) | `npx claude-mem install`, or `/plugin install` inside Claude Code | `make up` with Docker | none |
| License | MIT | Apache-2.0 | Apache-2.0 | n/a |

Where the others win: claude-mem needs nothing from the agent, it captures by hook in several coding agents, and it has a web viewer and more than a hundred thousand stars of road-testing; brain-core is new and little used. OpenMemory was built to share one memory across every MCP client on the machine. CLAUDE.md costs nothing.

Where brain-core wins: the memory is files you own and can edit, every write says which layer took it, a changed value is visible instead of silent, sources are captured before they are summarised, the agent folder comes with rules and hooks, every search result names its file and date, a weak match is reported as weak, and recall is measured against labelled answers, misses included.

**On public scores.** Researchers outside both projects tested Mem0 and claude-mem on coding tasks in [MemDev-Bench](https://arxiv.org/abs/2610.27524) (20 October 2026); four of its twelve authors work at a company, MemoraX AI. Nobody outside brain-core has tested brain-core. We ran the search half of LongMemEval-S ourselves. On keywords, the default, brain-core is behind agentmemory and level with plain SQLite. With its optional vectors on, it finds more, and is still behind agentmemory's best run and gbrain. Those are search scores, and Mem0's own are answer scores, so the two cannot be compared. The tables, the other projects' numbers and the commands are in [Does it work?](EVALS.md#longmemeval-s-a-public-set)

Pick claude-mem if you want zero-effort capture and do not need to read the memory yourself. Pick brain-core if you want to see, grep, and version what the agent remembers.

Sources: claude-mem README ([github.com/thedotmack/claude-mem](https://github.com/thedotmack/claude-mem/blob/9c32d16eae383a2a7c39dd5e08cc0a19f787a208/README.md)) and star count, read 2026-12-31; Mem0 README ([github.com/mem0ai/mem0](https://github.com/mem0ai/mem0/blob/01e71093f862b7a76d83384433f7be3a955da06e/README.md)), read 2026-12-31 for its scores and license; Mem0 OpenMemory docs (docs.mem0.ai/openmemory), read 2026-11-02. "Not documented" means the project's docs do not say, not that it cannot.

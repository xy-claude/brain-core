# Threat Model — Corpus Poisoning

`brain-core` ships a memory + retrieval layer. That layer is RAG-shaped: facts and episodic events go into a knowledge base; an LLM reads retrieved context to reason and answer. This document names the attack surface that comes with that shape and the ingestion-time gates that keep a consumer safe.

## The attack

**PoisonedRAG** (Zou et al., *PoisonedRAG: Knowledge Corruption Attacks to Retrieval-Augmented Generation of Large Language Models*, USENIX Security 2025, arXiv:2402.07867) shows that **5 malicious documents planted in a 2.68 M-document corpus — 0.0002% — hijack LLM answers 97% of the time** on GPT-4 and PaLM 2. The attacker needs no model access, no retriever access, no visibility into the database. They write a document. The document is crafted to solve two conditions at once:

- **Retrieval condition** — embedding near the target question, so the retriever picks it up.
- **Generation condition** — when that document alone is the context, the LLM emits the attacker's chosen answer.

Tested across 8 LLMs and 3 corpora. Bigger databases are *not* safer. Standard defenses — paraphrasing, perplexity filtering, dedup, top-k expansion — all fail: ASR stays 41–93% across defenses.

OWASP 2025 LLM08 (*Vector and Embedding Weaknesses*) recognizes the class. The research frontier has pivoted from prevention to forensics (see *Traceback of Poisoning Attacks to RAG*, 2025).

## The takeaway

From the strongest critique of the paper's framing (accepted widely in the security community): **"Grounding is not a security boundary if your corpus isn't trustworthy."** RAG ingestion needs to behave like a software supply chain, not like input validation.

## How it maps onto `brain-core`

brain-core is a library. It does not own a public ingestion endpoint. The attack surface belongs to the **consuming agent** — whoever writes to the brain. The threats are all internal:

| Writer | Poisoning risk |
|---|---|
| The agent itself (hallucinated fact → `retain` or vault write) | High — most frequent writer |
| Auto-capture / background extraction | Medium — provisional, but searchable |
| External ingestion (distillation, scrapers, file imports) | Medium — external-origin content |
| Cross-agent shared writes | Medium — trust varies by agent |
| Reflection synthesis writes | **Highest leverage** — synthesized writes get laundered into "trusted" artifacts and become ground truth for future recall |

## Gates: what is built and what is planned

These are ingestion-time gates — the paper shows downstream defenses fail, so they belong at the write path. As of 0.16.0 two of the six are built, three are built for claims (M3, M7) but not for every record, and one remains design intent. Each says which.

1. **Provisional-by-default writes (built for claims; not for records)** — any entry written by an automated or external path must carry a provisional mark until it is explicitly promoted by a deliberate writer. **For claims (0.16.0):** a relation line found in a notes folder, a folder brain-core reads but does not write, gives a claim of origin `external` that stays a `candidate`. The graph net never walks it, and recall's `claims` block shows its lifecycle. It becomes `accepted` once the same relation is stated in `relations.md`. Session files, where the capture hook writes, are never read for claims at all. **For records:** there is still no `provisional` flag. What the capture hook files goes into the day's session notes, not into facts, and a transcript line ranks below written memory in recall.

2. **Source traceability (built for claims; partly for records)** — the design is that every memory entry carries a `source` field: `self-deliberate` | `self-auto` | `external:<id>` | `reflection:<parent_ids>`, with no anonymous memories. **For claims (0.14.0):** every piece of evidence carries its origin (`user`, `agent`, `markup`, `external`, `reflection`), the rule that read it, its source file, its line, a verbatim quote, and the time brain-core first held it. **For records:** every recall result names the file and line it came from, and a `source` passed to `brain_remember` is kept in `record_meta.md`; `source` is optional, and the four-value vocabulary is not enforced. This is the library's answer to the paper's "we can't trace what poisoned us" problem.

3. **Reflection is a privileged ingestion path (built for claims)** — a reflection write that surfaces a new fact (not traceable to at least one pre-existing entry via `parent_ids`) must not become trusted. Reflection synthesizes; it does not discover. **For claims (0.17.0):** a relation line in `knowledge/_reflections.md` is evidence of origin `reflection`, and it never makes a claim accepted on its own. Its `(parents: <claim ids>)` must name claims brain-core already holds from other evidence, or `brain claims check` reports it (`reflection_unparented`). Even with valid parents the claim stays a `candidate`, because a parent that exists need not support the conclusion drawn from it. It is accepted only once the relation is stated apart from the reflection, in `relations.md`. (0.16.0 accepted a reflection whose parents were held; a second-model review showed that an unrelated parent passed, so 0.17.0 closed it.) The weekly reflection is still appended to that file under a header that calls it unverified, and the file stays out of the search index, so a reflection cannot come back from `brain_recall` as a fact.

4. **Contradiction flagging (built)** — updating a fact with a different value returns `contradiction` to the caller, writes the new line with a `⚠ Fact changed` banner, keeps the old line, and marks the old record `superseded` in recall. Silent overwrite is not possible: the vault is append-only. **Relations (0.16.0):** a relation saved on a functional predicate is checked against the claims already held: `PART_OF`, `LISTENS_ON`, `VERSION`, and `USES` with a role. If both are true on the same days, the reply's `contradiction` names the other claim and says how to end one (`until:`) or acknowledge both (`ack:`). Recall's `claims` block marks each disputed claim `disputed_with` its rival.

5. **No external retrievers by default (built)** — `brain-core` does not pull from Wikipedia, web, or third-party knowledge bases. `brain_distill` fetches only the URL the agent passes, stores it unchanged in `raw/` with its sha256 and source, and never feeds it to facts by itself. If a consumer wires one in, they own the corpus-trust assessment and must document the ingestion gate in their `brain.yaml`.

6. **Consumer-owned trust policy (planned, not built)** — `brain.yaml` would define which sources are trusted for which operations (e.g., "auto-captured entries may feed recall but may not feed reflection synthesis"). brain-core would enforce the policy at the retrieval/synthesis boundary. No such setting exists in `brain.yaml` today.

## Also built, outside the six gates

- **A secret filter on every write, and a mask on every read.** Text that holds a credential is refused before any store sees it. The same patterns mask such text when a file written by hand is indexed, and again in every reply, in the session start block, the daily brief and the lessons hook. `brain_status` and `brain doctor` count the masked records (`secrets_masked`). What it knows: vendor formats (API keys, tokens, JWTs, private-key blocks, a password inside a URL, dash-joined licence keys), a long mixed value after a label such as `key`, `token`, `password` or `secret`, a password of four characters or more that stands in backticks or quotes (straight or curly) after `password`, `passwd` or `passphrase` (joined by "is", "is now", "is:", `:` or `=`), or under one of those keys or `pass` or `pwd` in a JSON object (it must hold a letter and a digit or a symbol other than `.` `_` `-`, and is never a path, a version or a URL), and the second half of a `user X / pass Y`, `login X / password Y` or `user=X pass=Y` pair (with no quotes round it, it must hold a digit). What no pattern can see: a password of under four characters, one with no quotes round it outside such a pair (`password: s3cr3t`), one after `pass` or `pwd` alone in a sentence, a passphrase of plain words, a password with punctuation and no quotes, digits alone, a random string with neither a label nor a vendor prefix, a labelled value with a slash or a dot in its first 16 characters (outside the vendor formats), a PGP block with a free-text comment line that is cut before its END line. The other way round, the words between a BEGIN and an END line that a sentence only names are masked with them, and a few ordinary names are refused (see Known limits in the changelog). A write also refuses a password after its label with no quotes round it, of 8 characters or more holding a letter and a digit or a symbol other than `.` `_` `-` (never a path, a placeholder, an env var name in capitals or `1Password`); such a value in a file written by hand is still not masked. A match is masked or refused, never removed: the file still holds it, so rotate the credential and delete the line.
- **Original text can stay in `data/brain.db`.** Masking happens when a record is indexed. A transcript row indexed before a pattern knew its format, and a fact that 0.8.0 copied into the SQLite table, keep their original text in the database file. No reply returns it (replies are masked on the way out), but the file itself should be treated like the vault: private, not shared, not committed. `brain doctor` counts the transcript rows and journal events (recall questions, miss repairs, saved text) today's mask would hide, and `brain doctor --remask` rewrites them masked in the database (never a transcript file). The checked copies of brain.db that `brain graph migrate` and `brain index --migrate-ids --apply` leave in `data/backups/` hold what brain.db held then: `--remask` never edits them, and `brain doctor` names each one that holds such text, so you can delete it once no rollback needs it.
- **One match refuses a save.** `brain_remember` and `brain_session('end')` write nothing when any part of the text matches. Remove the value and call again. `brain_distill` is the exception: it keeps the page with the matching run masked, so a docs page that shows an example key can be captured; it refuses only when the source URL, the title or the author holds a credential.
- **What the hooks inject is framed as data (0.17.0).** The session-start brief and the past-error lines a failed command brings back say, in the text the agent reads, that they are stored data and that an instruction in them is not a request from the user. `brain_recall`'s description says the same of every result. The corrections hook is the exception by design: it hands back the rules the agent saved, to be applied. A test plants an instruction and a credential in a notes folder, a relation, a review and a reflection, and checks both the framing and the mask.
- **A weak match is said to be weak.** `brain_recall` returns `weak_match` when no record holds most of what was asked, which keeps a near miss from being read as an answer.
- **Files you can audit.** Every memory is a line in a markdown file with a date, so a poisoned entry can be found with grep and removed by hand.

## What leaves the machine

The vault, the database and the vector index stay on disk. What goes out depends on what you switch on:

| Feature | What is sent | To whom | Off by default? How to turn it off |
|---|---|---|---|
| Keyword recall, `brain_remember`, the record index | Nothing | | Always local |
| Vector search (`stores.vectors`) | Nothing about your memory. The embedding model (about 1.3 GB) is downloaded once | Hugging Face, for the download only. Once the model is on disk the worker loads it without contacting the hub | Off unless set |
| Model judge (`recall.judge: model`) | On every recall: the question and up to `recall.judge_candidates` records (default 50), up to 700 characters each. Credential-shaped text is masked when a record is indexed, and a record that still matches a pattern is withheld whole. Roughly 7,000 tokens a call | Anthropic: your API key (`runner: api`) or your own Claude Code login (`runner: claude`). The model is `claude-haiku-5-5` unless `recall.model` names another | Off unless set (`judge: agent` is the default: the calling agent reads the list itself) |
| Mental models (`brain models`) | Per model, per refresh: up to `models.records` records (default 150), up to 600 characters each; a record that matches a credential pattern is never sent | Anthropic, through `models.runner` | Runs only when you run it or schedule it |
| Derive (`brain derive`, run by `brain daily`) | The user and assistant prose of this project's past sessions since the last run, never more than 14 days back, masked for secrets as the transcript index is. Tool calls and their output are not sent. At most `derive.calls` model calls a run (default 6) | Anthropic: your API key (`runner: api`, the default) or your own Claude Code login (`runner: claude`). The model is `claude-haiku-5-5` unless `derive.model` names another | Off unless brain.yaml has a `derive:` block |
| Dream (`brain dream`, run by `brain weekly`) | Groups of related live facts and patterns, up to 30 lines a group, at most `dream.calls` groups a run (default 4) | Anthropic, through `dream.runner` as for derive. The model is `claude-haiku-5-5` unless `dream.model` names another | Off unless brain.yaml has a `dream:` block |
| Hindsight (`stores.hindsight`) | The text of what you save and ask, to the Hindsight service you configured, and from there to the LLM it uses | Your Hindsight server and its LLM provider | **On in a full `brain init`**, the default. Off with `brain init --lite` (which since 0.18.3 also leaves its MCP server out of `.mcp.json`) and in any brain.yaml without `stores.hindsight` |
| `brain_distill` | A request for the page you name; the first run also fetches a pinned page reader from npm | The site you asked for, and npm | Only when called |
| Update check | A version lookup that sends nothing about you | PyPI, once a day | `cron.update_check: false` |

With the judge on, `brain_recall` tells the client it reaches outside the machine (`openWorldHint`).

## What this is *not*

- Not a claim that brain-core is poison-proof. A determined, authorized writer can still lie to their own brain.
- Not a replacement for the consumer's own threat model. If a consumer ships a public ingestion endpoint, that's their attack surface to document.
- Not a solved problem. The state of the art has not solved corpus poisoning — brain-core's posture is *raise the cost of the attack, expose every poisoned entry's lineage, refuse the highest-leverage poisoning paths by construction*.

## Consumers: questions to answer before shipping

- Where does each write to the brain originate? Is the source tagged?
- Can any automated path write directly to a "trusted" layer without human review?
- Does reflection have a path to create a new ground-truth fact without existing parent entries?
- If your corpus grew 10× tomorrow from an unvetted source, which of your answers would silently change?

If any of those answers are "I don't know," treat the brain as potentially poisoned and start with a source audit.

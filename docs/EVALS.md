# Does it work?

Three evals, and they answer different questions: a synthetic vault in CI, a real vault, and [LongMemEval-S](#longmemeval-s-a-public-set), a public set you can run yourself.

**In CI, on a synthetic vault.** These prove the plumbing: nothing regresses, writes behave.

| Set | Hits |
|---|---|
| 28 recall tasks on a fixture vault, stratified: 20 single-hop, 2 multi-hop, 1 knowledge-update, 2 abstention, 3 temporal, each run three times (pass^3) | 28 / 28 |
| 11 write scenarios: dedup, value-change banner, relation routing, secret refusal | 11 / 11 |
| Growth: the fixture brain after thirty days of sessions scores higher than the same brain on day one on every defensible trait signal | holds |

The recall tasks there are judged by substring, and a question written in the note's own words always passes. They are a regression test, not proof of recall.

**On a real vault, against labelled answers.** 143 questions on one agent's vault of seven months (about 3,200 records), each labelled with the record that answers it. The questions and the labels were written by a model reading the records (11 use the owner's own past words); no person has checked them yet. A question asked in other words can fail, and many did. "Found" means the right record is in the top ten.

| Question type | 0.4 | 0.5.1 |
|---|---|---|
| Reworded (the memory says it differently) | 13 / 75 | 51 / 75 |
| Same words as the memory | 20 / 20 | 20 / 20 |
| A changed value: the new one must come before the old | 5 / 9 | 7 / 9 |
| By date | 0 / 8 | 7 / 8 |
| Needs several records | 2 / 8 | 5 / 8 |
| Not in memory: must be flagged, not answered | 6 / 12 | 11 / 12 |

How to read it. The index alone took reworded questions from 13 to 31; search keys took them to 51, and those keys were written by a model that never saw the questions. A vault with no keys starts near 31. A third of reworded questions still miss, which is what miss repair is for. Median keyword recall on these questions is about 105 ms (p95 167 ms) on 0.23.2, with the vault grown to about 7,200 records; it was about 45 ms at 3,200. With Hindsight on the recall path it was about 2 s and found the same 50 of 75, which is why 0.23.0 removed it. This is one vault and one set of model-written questions, not a public benchmark.

**A small embedding model was tested and tied.** With search keys in place, the same 143 questions were run with a local embedding model (potion-retrieval-32M, 3,153 records embedded in 0.1 s) blended into the keyword ranking. The best blend found 7 questions keywords missed and lost 4 that keywords had, for 113 of 143 against 110: a gain inside the noise, paid for with a changed value coming back ahead of its replacement and a missed date question. Meaning alone scored 89. Search keys and this model caught largely the same misses, and keys cost nothing at query time, so this model was not adopted. The test covers one small static model blended by score. A stronger model used as a second search beside keywords, with the scores never blended, was measured next and did help; it ships as opt-in vector search: see below. The same tie showed with Hindsight on the recall path (50 of 75 both ways).

**Hybrid recall (optional, experimental).** `stores.vectors` adds a second search by meaning beside the keyword index, and `recall.judge: model` lets a model read the best candidates and pick the ones that answer, or say that none does. Both are off unless you set them, and without them recall is exactly the keyword recall above.

```yaml
stores:
  vectors: {model: Qwen/Qwen3-Embedding-0.6B}   # pip install "brain-core-mcp[vectors]", then `brain index`
recall:
  judge: model          # default: agent (the calling agent reads the list itself)
  runner: claude        # your own Claude Code login; `api` needs a key
  # model: claude-haiku-5-5   # the default, and the model the numbers below were measured with
```

With the judge on, every recall sends the question and up to 50 records to that model; with it off, recall sends nothing anywhere. [docs/THREAT_MODEL.md](THREAT_MODEL.md) lists what each feature sends.

Measured on the same vault with a larger set: 446 questions (299 to tune on, 147 held out and opened once per stage), each run compared with the one before it question by question. The 143 above are in it; the other 303 were drafted by a model from the records and each answerable one was checked once by a second model. No person has checked the labels yet, and the judge is a model of the same family, so read the numbers as a comparison between settings, not as an absolute score. These are the figures of 0.9.0.

| Recall | Tuning set (299) | Held out (147) | Broken against keywords |
|---|---|---|---|
| Keywords and search keys (the default) | 197 | 98 | |
| + vector search, joined by rank | 231 | 115 | 4 and 1 |
| + a model judge (`claude-haiku-5-5`) | 264 | 134 | 0 and 0 |

How large the gain is depends on who wrote the question. With everything on, the 143 older questions go from 110 to 127 (12 points) and the 303 drafted ones from 185 to 271 (28 points). On the 11 questions in the owner's own past words it is 8 to 10, too few to conclude from. Expect something between 12 and 28 points on a vault like this one, and less on a vault whose records carry no search keys: the question set over-samples records that have them.

What moved, on the held-out questions: reworded 30 to 47 of 53, questions that need several records 8 to 14 of 17, changed values 7 to 11 of 12, questions whose answer is not in memory correctly refused 14 to 19 of 19, exact identifiers 17 to 18 of 18.

The three ways a recall goes wrong, on all 446 questions:

| | Keywords | + vectors | + judge |
|---|---|---|---|
| False answer: not in memory, and not flagged | 19 of 57 | 19 of 57 | 2 of 57 |
| False refusal: answerable, flagged as a miss | 104 of 389 | 104 of 389 | 12 of 389 |
| Missed with no warning: answerable, the right record not returned, nothing says so | 70 of 389 | 42 of 389 | 36 of 389 |

The last row is the one that matters most and the judge does not remove it: about one answerable question in eleven comes back without its record and without a warning. It is an upper bound (a label can miss a second record that also answers), and it is why `not_in_memory` and `thin_recall` tell the agent to search again in other words before it answers.

How it works. Each search puts forward its best 150 records and the lists are joined by rank, never by score. A record holding an exact identifier from the question (a port, a version, a file name) goes first. A day named in the question adds that day's records. A record another one replaced never stands above its replacement. Then the judge reads the best 50 with their dates and returns the numbers of the ones that answer; it can only point at records it was shown, and if it fails or takes longer than `recall.judge_timeout` (60 s), recall returns its own order and says so. Reading 100 instead of 50 was measured: 403 against 398 of 446 (13 fixed, 8 broken, p 0.38) for twice the tokens, so the default stays 50 (`recall.judge_candidates`).

What it costs. The embedding model is held by one small worker per machine, shared by every agent, started on the first call and gone after five idle minutes: about 1.6 GB of memory while it answers (2.7 GB during a full index), 1.3 GB on disk, plus the library (about 850 MB). On an Apple Silicon GPU a question takes about 45 ms to embed once the worker is up and a 5,400-record vault indexes in about five minutes; on CPU alone indexing is too slow to be practical. A recall on keywords alone takes about 105 ms on 0.23.2 with about 7,200 records (45 ms at 0.9.0). At 0.9.0 it took about 150 ms with vectors and about 4 s with the judge, which is one model call of roughly 7,000 tokens per recall. Unix only for now: on Windows the vector search stays off and recall answers from keywords.

What is not solved. Three of 37 changed-value questions still do not show the current value first. Against 0.8.0 the totals are level (keywords 295 against 292, vectors 346 against 343, judge 398 against 395), but the labelled record stands first less often (with the judge 273 against 297): the reader now takes in more records and the judge orders its picks differently, and in 32 of the 37 questions that lost first place the labelled record is at place two to four. The test asks plain questions and counts a hit anywhere in the top ten; agents often send keyword strings and ask for fewer results, and that has not been measured. Embedding records together with their keys and dates was tried and dropped (8 fixed, 5 broken). A larger embedding model was not tried. It is one vault and model-written questions, not a public benchmark.

```bash
python tests/eval/run_recall.py --config ~/Agents/Atlas/brain.yaml                          # the CI tasks, on your vault
python tests/eval/run_gold.py --config ~/Agents/Atlas/brain.yaml --questions mine.yaml      # your own labelled questions
python tests/eval/from_repairs.py --config ~/Agents/Atlas/brain.yaml >> mine.yaml          # questions from real misses the agent repaired
```

## LongMemEval-S, a public set

[LongMemEval](https://github.com/xiaowu0162/LongMemEval) (MIT) has 500 questions. Each comes with its own pile of about 48 chat sessions, and one to six of them hold the answer. For 470 questions the answer is there. For the other 30 it is not, and the right reply is to say so.

What this measures, and what it does not:

- **It is a search score, not an answer score.** It asks if the right sessions come back. No model answers the question and nothing grades an answer. Do not put it beside a score for right answers, such as the ones Mem0 and supermemory publish.
- **It searches raw chats.** Each session was one markdown page. Nothing was saved through `brain_remember`, so it says nothing about how well an agent chooses what to keep, or about search keys, which these pages do not have.
- **We ran it ourselves,** on 0.24.0, from 28 to 31 December 2026. The commands are below.

The strict score comes first: every session that holds the answer is among the first five sessions.

| brain-core 0.24.0 | What is on | All answer sessions in the top 5 (of 470) | 95% interval | At least one (of 470) |
|---|---|---|---|---|
| Keywords | the default | 397, 84.5% | 80.9 to 87.5 | 452 |
| + local vectors | opt-in, a local embedding model, no LLM call | 430, 91.5% | 88.6 to 93.7 | 464 |
| + a model judge | opt-in, vectors on, each recall calls `claude-haiku-5-5` | 446 to 447 in three runs, 94.9 to 95.1% | 92.5 to 96.7 | 469 in each |
| Raw transcripts | the store that reads Claude Code chats, keywords | 362, 77.0% | 73.0 to 80.6 | 445 |
| Word match, no index | no brain-core, the baseline | 339, 72.1% | 67.9 to 76.0 | 417 |

Three questions have six answer sessions, so 467 is the most any row can reach. Vectors gained 33 questions over keywords and lost none. The judge gained 17, 17 and 16 more in its three runs, and lost none in any of them.

By question type, all answer sessions in the top 5:

| Question type | Keywords | + vectors | + judge, three runs |
|---|---|---|---|
| Needs several sessions | 87 / 121 | 104 / 121 | 114 to 115 / 121 |
| About time | 99 / 127 | 106 / 127 | 111 to 112 / 127 |
| A preference | 22 / 30 | 28 / 30 | 29 / 30 |
| A fact that changed | 69 / 72 | 72 / 72 | 72 / 72 |
| What the user said | 64 / 64 | 64 / 64 | 64 / 64 |
| What the assistant said | 56 / 56 | 56 / 56 | 56 / 56 |

"A fact that changed" asks only that both the old and the new session come back. It does not check that the new value comes first.

**False "not in memory".** Recall can say that nothing it found answers the question. Here is how often it said so, wrongly and rightly:

| | Wrongly, the answer was there (of 470) | Rightly, it was not (of 30) |
|---|---|---|
| Keywords (the default) | 143 | 18 |
| + local vectors | 143 | 18 |
| + a model judge, three runs | 28 to 34 | 22 to 24 |

The first two rows are the same because the flag is read from the keyword search alone. It is a warning and the results still come with it: in 101 of the 143 with keywords, and 119 of the 143 with vectors, every answer session was in the top five anyway. With the judge it was 33 of 34, 27 of 28 and 31 of 33. (Raw transcripts are flagged every time, by design: recall does not count a chat line as written memory.)

**The judge, run three times.** A model can answer differently each time, so one run is not enough. The tables above give the range where the runs differ.

| Run | All answer sessions in the top 5 (of 470) | Wrongly "not in memory" (of 470) | Rightly "not in memory" (of 30) |
|---|---|---|---|
| 1 | 447 | 34 | 22 |
| 2 | 447 | 28 | 24 |
| 3 | 446 | 33 | 22 |

### What a real reply holds

The scores above rank a longer list than an agent reads. So on 31 December all 500 questions were asked again the way an agent asks: ten records, the normal token limit, no judge. The set marks the messages that hold the answer. Are they in the reply?

| Of the 470 answerable | Keywords (the default), `concise` | Keywords, `detailed` | + vectors, `concise` | + vectors, `detailed` |
|---|---|---|---|---|
| Every answer session is in the reply | 403, 85.7% | 402, 85.5% | 430, 91.5% | 430, 91.5% |
| Every marked message is in the reply | 331, 70.4% | 331, 70.4% | 374, 79.6% | 374, 79.6% |
| Every marked message, uncut | 283, 60.2% | 331, 70.4% | 324, 68.9% | 374, 79.6% |
| Average reply, in tokens (about) | 1,940 | 4,211 | 1,889 | 3,708 |

`concise` is what recall returns unless the agent asks for `detailed`. The first row can be higher than the strict score because ten records can come from more than five sessions.

The right session often comes back without the right message. With vectors, questions that need several sessions lose the most: every marked message came back for 70 of 121. Questions about what the assistant said lose to the cut: the message came back 56 of 56 times, but whole in only 12 with `concise`, which cuts a record at 600 characters, and in 56 with `detailed`. A cut message can still show the answer, so the uncut row is a floor. A message counts as found when its first 50 letters and digits are in a result from its own session. In 32 of the 470 questions, at least one answer session has no marked message, so there the message rows ask for less than the whole answer. Tokens are counted as characters divided by four, and each result names its file, so they shift a little with the length of your folder's path.

### Beside other projects

This is not one controlled test. Each project ran its own, with its own setup, and we ran none of theirs. The numbers are from their reports, read on 31 December 2026 at the commits linked. "Computed by us" means the project does not print the number, and we counted it from the rows it published.

Strict, all answer sessions in the top 5, of the 470 answerable:

| System | What is on | Score |
|---|---|---|
| agentmemory, build of 29 December 2026, not released ([scores][am-bge]) | keywords, local embeddings; no LLM call | 454, 96.6% |
| gbrain 0.60.37.0, October 2026, with a reranker ([report][gb-oct]) | keywords, hosted embeddings, hosted reranker; no LLM call | 452, 96.2% (451 on its default settings) |
| **brain-core 0.24.0, vectors and judge on** (opt-in) | keywords, local embeddings; one hosted LLM call per question | 446 to 447, 94.9 to 95.1% |
| gbrain 0.60.806.0, December 2026 ([report][gb-dec]) | keywords, hosted embeddings, hosted reranker; no LLM call | 446, 94.9% |
| gbrain 0.60.37.0, October 2026, no reranker ([same report][gb-oct]) | keywords, hosted embeddings; no LLM call | 437, 93.0% (434 on its default settings) |
| **brain-core 0.24.0, vectors on** (opt-in) | keywords, local embeddings; no LLM call | 430, 91.5% |
| MemPalace, hybrid v4 with reranking, April 2026 ([rows][mp-llm]) | keywords, local embeddings; one LLM call per question | 423, 90.0%, computed by us |
| agentmemory, build of 28 December 2026, not released ([report][am-rr]) | keywords; no LLM call | 411, 87.4% |
| agentmemory 0.9.37, scored 19 commits before its release ([report][am-dec]) | keywords; no LLM call | 409, 87.0% |
| MemPalace, raw, April 2026 ([rows][mp-raw]) | local embeddings; no LLM call | 403, 85.7%, computed by us |
| SQLite FTS5, run by agentmemory ([report][am-dec]) | keywords; no LLM call | 400, 85.1% |
| **brain-core 0.24.0, the default** | keywords; no LLM call | 397, 84.5% |
| agentmemory, an older run ([rows][am-hyb]) | keywords, local embeddings; no LLM call | 386, 82.1%, computed by us |
| Word match, no index (our run; [agentmemory's][am-oct] gives the same) | words; no LLM call | 339, 72.1% |

With vectors on, brain-core is behind agentmemory's best run and behind gbrain, with or without gbrain's reranker. On the default, it is behind agentmemory's keywords and level with plain SQLite. The judge closes most of the gap, but it pays for an LLM call on every question, and the two rows above it do not.

A newer gbrain build, 0.60.885.0, was measured on 327 of the 470 and found [315][gb-new]. On those same 327 questions brain-core found 303 with vectors, and 312 to 313 with the judge.

The setups differ. In the keyword rows, agentmemory and SQLite index whole sessions; brain-core indexes each message, walks its ranked records until it has five sessions, and uses the question's date. gbrain's 452 and 437 also fill five sessions. Its 446 counts the sessions in its first five results, which can be fewer than five. agentmemory's 454 comes from a ranking in its benchmark code: [its own guide][am-local] says of these adapters, "None changes the production search path." We found no score for a later agentmemory release than 0.9.37; the newest is 0.9.40.

Some of these systems were tuned on this set. gbrain says it was, MemPalace fixed its hybrid v4 on three questions from it, and agentmemory says of its public test questions, this set among them, that they ["informed development"][am-ci]. No search setting in brain-core 0.24.0 was chosen on these questions: its search code last changed on 7 December, and we first ran this set on 28 December, after the release.

Some projects print the softer "at least one" score over all 500 questions, the 30 unanswerable ones included. There, one session is enough for a question that needs three. brain-core gets 482 on the default (96.4%) and 494 with vectors (98.8%), MemPalace prints [96.6%][mp] for its raw mode (April 2026), and YourMemory prints [95.8%][ym] (with 84.8% strict, its own count over 500). A MemPalace maintainer [said in April it should no longer be a headline][mp-29].

The embedding models differ too: Qwen3-Embedding-0.6B here; bge-small-en-v1.5 in agentmemory's best run and all-MiniLM-L6-v2 in its older one; OpenAI's text-embedding-3-large in the gbrain rows; all-MiniLM-L6-v2 for MemPalace; multi-qa-mpnet-base-dot-v1 for YourMemory. MemPalace and YourMemory index only what the user said.

[am-dec]: https://github.com/rohitg00/agentmemory/blob/03e50c6491c61261e3bdcb089bf32d4ab21e5e09/docs/benchmarks/2026-12-15-retrieval.md
[am-bge]: https://github.com/rohitg00/agentmemory/blob/03e50c6491c61261e3bdcb089bf32d4ab21e5e09/website/public/benchmark-grades.json
[am-local]: https://github.com/rohitg00/agentmemory/blob/03e50c6491c61261e3bdcb089bf32d4ab21e5e09/docs/benchmarks/local-evaluation.md
[am-ci]: https://github.com/rohitg00/agentmemory/blob/03e50c6491c61261e3bdcb089bf32d4ab21e5e09/docs/benchmarks/ci.md
[am-oct]: https://github.com/rohitg00/agentmemory/blob/03e50c6491c61261e3bdcb089bf32d4ab21e5e09/docs/benchmarks/2026-10-28-retrieval-evaluation.md
[am-rr]: https://github.com/rohitg00/agentmemory/blob/03e50c6491c61261e3bdcb089bf32d4ab21e5e09/website/public/retrieval-report.json
[am-hyb]: https://github.com/rohitg00/agentmemory/blob/03e50c6491c61261e3bdcb089bf32d4ab21e5e09/benchmark/data/longmemeval_results_hybrid.json
[gb-oct]: https://github.com/garrytan/gbrain-evals/blob/2a01bd9179c8716e859e9340ddbeba85763dec67/docs/benchmarks/2026-10-04-longmemeval-opaque-followups.md
[gb-dec]: https://github.com/garrytan/gbrain-evals/blob/2a01bd9179c8716e859e9340ddbeba85763dec67/docs/benchmarks/2026-12-05-readme-refresh-v060806-longmemeval.md
[gb-new]: https://github.com/garrytan/gbrain-evals/blob/2a01bd9179c8716e859e9340ddbeba85763dec67/docs/benchmarks/2026-12-24-newest-models-longmemeval.md
[ym]: https://github.com/sachitrafa/YourMemory/blob/d061a8066bc6f60a986007d86092d8159abf35a6/BENCHMARKS.md
[mp]: https://github.com/MemPalace/mempalace/blob/8815db887bd3c6a078cc9bcdffacecf5f898b408/benchmarks/BENCHMARKS.md
[mp-raw]: https://github.com/MemPalace/mempalace/blob/8815db887bd3c6a078cc9bcdffacecf5f898b408/benchmarks/results_mempal_raw_session_20260414_1629.jsonl
[mp-llm]: https://github.com/MemPalace/mempalace/blob/8815db887bd3c6a078cc9bcdffacecf5f898b408/benchmarks/results_mempal_hybrid_v4_llmrerank_session_20260414_1659.jsonl
[mp-29]: https://github.com/MemPalace/mempalace/issues/29#issuecomment-4215697566

### Run it yourself

In a clone of this repo, on macOS or Linux. The last install line puts in the released 0.24.0, the version these rows are from; leave out `[vectors]` if you only want the first three arms.

```bash
curl -fL -o /tmp/longmemeval_s_cleaned.json https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/resolve/98d7416c24c778c2fee6e6f3006e7a073259d48f/longmemeval_s_cleaned.json
shasum -a 256 /tmp/longmemeval_s_cleaned.json   # on Linux: sha256sum /tmp/longmemeval_s_cleaned.json
# it must print d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442
uv venv --python 3.12
uv pip install 'brain-core-mcp[vectors]==0.24.0'

# keywords, and what a real reply holds: no model to download
.venv/bin/python tests/eval/run_longmemeval.py --data /tmp/longmemeval_s_cleaned.json --work /tmp/lme --out /tmp/lme-rows.jsonl --arms grep,transcripts,pages --reply
# vectors, and the same: downloads a 1.3 GB model, and is slow without a GPU
.venv/bin/python tests/eval/run_longmemeval.py --data /tmp/longmemeval_s_cleaned.json --work /tmp/lme --out /tmp/lme-rows.jsonl --arms vectors --reply
# the judge: 500 model calls through your Claude Code login
.venv/bin/python tests/eval/run_longmemeval.py --data /tmp/longmemeval_s_cleaned.json --work /tmp/lme --out /tmp/lme-rows.jsonl --arms judge

# compare your rows with the published ones; a judge can answer differently each time, so its rows need not match
.venv/bin/python -m tests.eval.longmemeval_rows /tmp/lme-rows.jsonl --run 1 --check
```

`--sample 20` asks 20 questions spread over the types. A rerun with the same `--out` goes on where it stopped, and asks again any question whose vectors or judge failed. If the embedding worker stops, wait five minutes and run the same command again.

The data is `longmemeval_s_cleaned.json` (277 MB, MIT) from [xiaowu0162/longmemeval-cleaned](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned) at revision `98d7416c24c778c2fee6e6f3006e7a073259d48f`. It is not copied here. Every row of our runs is in [`longmemeval-0.24.0.csv`](../tests/eval/longmemeval-0.24.0.csv), and what each real reply held is in [`longmemeval-0.24.0-reply.csv`](../tests/eval/longmemeval-0.24.0-reply.csv): question ids and results, no text.

How long all 500 took on an Apple M4 with 16 GB, without `--reply`:

| Arm | Time |
|---|---|
| Word match | seconds |
| Raw transcripts | about 3 minutes |
| Keywords | about 4 minutes |
| Vectors | about 5.3 hours, nearly all of it embedding 180,296 texts (9,731 more were already made; a fresh run makes about 190,000). They are kept in `--work` (1.5 GB) |
| Judge, run 1 | about 34 minutes with the embeddings already made; the middle recall took 3.8 seconds |

The `ms` column is not a speed test. The keyword times include building the index, and the arms ran on different days on a Mac that was short of memory.

These 500 questions are now used up as a fair test for some fixes: the 600-character cut above, and the 700 characters of a record the judge reads, were both found on them. 0.24.0 is the baseline. A later score on the same questions, after a fix for either, is tuned to them and will say so.

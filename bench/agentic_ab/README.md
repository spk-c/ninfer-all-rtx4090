# Agentic A/B benchmark: a control build vs this build

A black-box A/B benchmark of two `ninfer-serve` builds serving the same model on the same GPU,
driven by a closed-loop replay of real agentic coding traffic over the OpenAI chat-completions
API. The treatment runs the checkpoint-catalog prefix cache (`--use-original-prefix-caching`);
an optional third arm runs the same build on the hybrid prefix cache (`--use-alt-prefix-caching`),
this line's default. It produces a
README-style comparison table covering:

- **prefix-cache hits** (tokens served from cache, continuing turns that had to re-prefill);
- **time to first token**, split into continuing-session turns (cache retention) and new long
  prompts (prefill speed);
- **raw prefill tok/s** on requests that had no cache hit in any arm;
- **output tok/s** per second of engine decode time, with one request decoding, two requests
  decoding, and at the run's own batching, each with a 95 % interval, split into engine speed
  (decode rounds/s) and speculative acceptance (tokens per round).

The replay checks finish, usage and the terminal SSE marker before counting a response as
complete. Tool calls require an ID, a function name and a complete JSON argument object.
Planned disconnects are recorded separately from transport and protocol failures. Completed
assistant messages are fingerprinted in the client log for output comparison.

Metrics come from each serve's own request log (`--request-log-jsonl`); the client only supplies
the request classification.

## Files

| File | Purpose |
|---|---|
| `workload.py` | Deterministic scenario: personas, observations and session timeline (`python workload.py` prints a summary). |
| `runner.py` | Calibrates a common `--max-context`, runs the treatment, the optional alt arm, then the control, drives the workload, calls the analyzer. |
| `analyze.py` | `python analyze.py <run_dir>`: joins client and serve logs, writes `report.md` and `summary.json`; `--aggregate` combines several seeds' runs. |
| `build_control.bat` | Windows build of the control's `ninfer-serve` from a control checkout. |

Each run writes to `profiles/bench/agentic_ab/<timestamp>/` (gitignored): `runner.log`,
`config.json`, `plan.json`, `report.md`, `summary.json`, and per arm `client.jsonl`,
`request_log.jsonl`, `serve.log`, `arm.json`. A run over several seeds has one such directory per
seed (`seed-<n>/`) and the combined `report.md` above them.

## What the workload models

The shape comes from logged coding-agent traffic (~3,300 requests from Qwen Code and Claude Code
style clients): prompts of 30K-210K tokens (median ~100K) that grow by a few
hundred to a few thousand tokens per turn, short tool-calling answers (median ~380 tokens,
p90 ~4,000) with thinking on, `max_tokens: 64000` on every agent turn, periodic compaction,
subagent fan-outs, whole-history side calls, retries, aborted requests, and several sessions
sharing one serve with up to eight requests in flight.

One run replays three interleaved sessions plus eleven subagents (130 requests at scale 1.0):

| Actor | Persona | What it does |
|---|---|---|
| A | Claude-Code-like (20 tools, ~13K-token system+tools) | Resumes a ~85K-token C++ session (cold), runs a tool loop, fans out 4 explore subagents, loops on to ~125K, compacts, restarts from the summary, fans out 3 more subagents, then waits for B and C to finish and wraps up alone: a last loop, a review subagent and a long pull-request write-up. |
| B | Qwen-Code-like (17 tools, ~11K) | Resumes a ~60K Python session, loops (a user retry, a loop-detection side call), launches two research subagents at once, sits idle while A compacts, comes back, loops, sends a second side call, has its older tool results cleared by the client (all but the last 20), loops. |
| C | Claude-Code-like | Resumes a ~25K tests/docs session, loops, receives a pasted ~16K-token CI log that the client aborts after 1.5 s and re-sends, launches a review subagent, loops. |
| explore-1..7, survey-1..2, review-1..2 | Subagent personas (6 tools, ~12-15K shared prefix) | 4-5 read-only research or review turns each, final report. |

The three resumes run one after another before the sessions start interleaving, so they are
clean, isolated cold prefills of ~25K, ~55K and ~80K tokens. Four agent turns ask the model to
rewrite or edit a file it has just read (copy-heavy output). B's concurrent subagent pair and A's
solo wrap-up give every arm sustained stretches of two-request and one-request decoding, whatever
its prefill speed does to the interleaving elsewhere.

**Closed loop, identical observations.** Every observation the client sends (tool results, user
messages, subagent reports, the post-compaction summary) is generated before the run from real
files, diffs and history of this repository at a pinned commit (`AB_CORPUS_COMMIT`, default
`34c53fac`), so every arm receives byte-identical observations. The assistant turns are each
arm's own streamed output (reasoning, content and tool calls), fed back as an agent client does;
that is what makes the engine's private-endpoint reuse behave as in production. Observations
answer the model's tool calls by id whatever it asked for, so every arm sees the same token
growth. Each request carries a `seed` that is identical in every arm; it also tags the request
in the serve log.

**Lock-step main sessions.** Once resumed, A, B and C take their turns in rounds: a session
sends its next request only when every other session in the rounds is also ready to send, and
within a round the scripted tool and user delays, identical in every arm, set the order. A
session leaves the rounds while it waits on its subagents or on another session, and when it
finishes, so the rounds never stall. Without them, a faster build runs one session ahead of the
others and changes which session's prefix is evicted at the device-KV limit, so the cache rows
would partly measure speed.

**Sampling.** Every request sends `temperature 1.0`, `top_p 0.95`, `top_k 20`, as 97 % of the
logged requests did.

What differs between arms is only what should: the model's sampled text (the kernels differ
numerically, so outputs diverge after a few tokens), and therefore interleaving and queueing.
Rates, cache fractions and per-class averages are comparable; absolute completion totals are not.
Sampled answer lengths are heavy-tailed, as in the logged traffic: the longest 8 % of turns write about
45 % of all output, and which turns run long changes with every run, so one run is one draw.
Several workload seeds (`--seeds`) show how much a result depends on the particular session.

## Fairness

- **Control = the build this line is compared with**, for example the previous release or
  upstream at the commit this line has merged. A control built from an older upstream would
  credit this line with upstream's own newer work.
- **Same launch configuration.** The treatment runs the launch script's flags (`AB_LAUNCH_SCRIPT`,
  a `.bat` or shell script whose `ninfer-serve` line gives the model and flags) plus
  `AB_TREATMENT_EXTRA_FLAGS`. The control runs the same flags minus the ones its `--help` does not
  advertise.
- **Same host RAM.** A control without `--host-cache-mib` gets the split this build's checkpoint
  catalog resolved at startup (host state slots, host KV bytes, private continuations, long
  anchors, shared prefixes) as explicit flags.
- **Same context.** A build that keeps VRAM spare under `--kv-capacity auto` may not start at the
  script's context. The runner tries the script's value first, then 200000, 180000, 170000,
  160000, and runs every arm at the first one the control starts with.

## Running it

1. Stop any server on the port and let the GPU go idle (the runner checks both and refuses
   otherwise; it never starts or stops another server).
2. Build the control, for example from a worktree of the commit to compare with (on Windows,
   `build_control.bat configure` and `build_control.bat build` with `AB_CONTROL_SRC` and
   `AB_CONTROL_BUILD` set).
3. Run the arms:

   ```bash
   AB_LAUNCH_SCRIPT=launch.sh AB_CONTROL_EXE=<control>/build/apps/ninfer-serve python3 runner.py
   ```

   `--arms treatment,alt,control` adds the hybrid-prefix-cache arm (the arms always run in that
   order by default). `--alternate-order` reverses the order on every second seed and records
   the order in each seed's configuration. `--seeds 42,43,44` runs every arm once per seed, into
   `<out>/seed-<n>`, and writes a combined report to `<out>/report.md`; each seed replays
   different observations. `--ctx N` skips calibration, `--scale F` stretches or shrinks the
   session loops (0.3 is a quick smoke run and retains the scheduled cancellation/retry), `--dry-run` prints the plans and flags.
   `--use-launch-cache` keeps the supplied cache policy for both arms. Use it for families such
   as Inkling 2 that manage their own cache and reject the Qwen catalog flag. It runs without
   the alternate hybrid arm.
   `python3 analyze.py <run_dir>` re-renders a report from whichever arms the run directory holds;
   every arm is compared with the control. `python3 analyze.py --aggregate <out> <run_dir>...`
   re-renders the combined report.

| Variable | Default |
|---|---|
| `AB_LAUNCH_SCRIPT` (or `AB_LAUNCH_BAT`) | required |
| `AB_MODEL` | the model path in the launch script |
| `AB_TREATMENT_EXE` | `build/apps/ninfer-serve` (or `apps/Release/`) in this checkout |
| `AB_CONTROL_EXE` | `bench/agentic_ab/control/build/apps/ninfer-serve` |
| `AB_TREATMENT_EXTRA_FLAGS` | none |
| `AB_ALT_EXTRA_FLAGS` | `--use-alt-prefix-caching` (added to the treatment's flags, whose catalog-only flags the alt arm drops) |
| `AB_HOST` / `AB_PORT` | `127.0.0.1` / `8080` |
| `AB_OUT` | `profiles/bench/agentic_ab` in this checkout |
| `AB_CORPUS_REPO` / `AB_CORPUS_COMMIT` | this checkout / `34c53fac` |

A run is marked invalid (non-zero exit, warning in the report) if any workload request fails.
The client parses complete SSE events, validates UTF-8 and requires a finish reason, token usage,
and `[DONE]` for completed requests. The client journal stores the exact request-body SHA-256,
the reconstructed assistant-message SHA-256 for successful requests, and monotonic send,
first-output and completion timestamps. Wall-clock timestamps remain available for log alignment.

## Scored coding workloads

`scored_replay.py` drives a local NInfer server through Chat Completions with fixed seeds and
greedy sampling. `--task read` scores the exact expression retrieved through a tool.
`--task mixed` checks a code edit and test loop. `--task long` reads a pinned public repository
reference, checks an edit, asks the model to compact its history, then checks a second edit and
both functions. The fixture accepts bounded Python return expressions. Its scorer runs broader
arithmetic coverage than the model-facing test tool. The GPU clock, host cache and launch settings
should be matched before comparing arms. The existing actual-Qwen-Code replay remains a separate
test of client behavior.

Pass one or more `--task` options, an isolated loopback `--port`, and a fresh `--out` directory.
For long runs, pass the same pinned UTF-8 repository text file via `--reference` in every arm.
The output includes per-task wall time, pass/fail, tool-result digests and the per-request client
journal. Score failures remain in the output and produce exit code 1. Run with the server's
`--request-log-jsonl` enabled. After the run, use
`scored_metrics.py --scores-dir DIR --server-journal PATH --out METRICS.json`
to verify token counts and join the two journals by unique seed and server instance.
The output includes per-request TTFT, wall time, queue wait and maximum SSE output gap where
observed. Keep GPU power and VRAM observations alongside the run.

## Greedy logprob replay

Build `ninfer_qwen_logprob_probe` with `NINFER_BUILD_BENCHMARKS=ON`. Run
`compare_qwen_logprobs.py --probe PATH --artifact PATH --out NEW_DIR` to recreate the two
historical prompts and run K0, K5 and K7 with the same explicit KV capacity and N0.
`--host-cache-mib` applies a single setting to all three arms. The driver validates prompt length
and checks that turning on logprobs preserves each arm's output. `comparison.json` records the
first token and top probabilities where two arms disagree. The probe runs the Engine directly.
It diagnoses differences in greedy execution and does not score model quality.
The report also flags when the client's context guard had to clear old tool results to keep a
prompt 24K tokens under `--max-context`.

## Reading the report

- **TTFT** includes queueing: two lanes serve up to seven requests in flight. The report also
  gives the average queue wait and TTFT without it.
- **Brackets on the TTFT and cache rows** are 95 % block-bootstrap intervals over stretches of
  10 consecutive requests: how much the number moves with which stretches of the run it
  contains. They cannot show how differently another run would interleave; the combined report
  over several seeds shows that, as the mean with the min-max over seeds, and each arm's change
  against the control computed per seed.
- **Continuing-session turns** are tool-loop turns, retries, the post-idle turn, the
  post-history-edit turn and the abort retry; cache retention decides their TTFT. **New long
  prompts** are the resumes, compaction and side calls; prefill speed decides theirs.
- **Re-prefilled turns** are split into main-session and subagent turns: losing a 100K main
  session costs far more tokens than losing a 15K subagent, so the two tell different stories.
- **Prefill tok/s with no cache hit** is token-weighted (total prefilled tokens over total
  prefill time) over requests that had no hit in any arm and prefilled at least 4,096 tokens,
  with a separate 32K+ row; the per-request table shows them by size.
- **Output tok/s** is the decode tokens the server committed per second of the engine's own
  decode time: device wait plus host work of decode rounds, from the serve's ~5 s throughput
  records. Prefill chunks and idle time do not dilute it, and ngram copies count as output.
  The *one request* and *two requests* rows use only the records in which every decode round ran
  that many requests, so a build's batching mix cannot move them. The *all* row takes every decode
  record at the batching the run produced, so faster prefill that keeps both lanes decoding shows
  up there. Brackets are 95 % block-bootstrap intervals over ~30 s stretches of decoding: how much
  the rate moves with which turns happened to decode. A row with less than ~150 s of decoding
  shows its seconds instead of an interval.
- **Output tok/s = decode rounds/s × tokens per round.** Rounds/s is the engine's own speed at
  that batch size (kernels and host work) and varies only a few percent across a run. Tokens per
  round is speculative acceptance: it moves with what the model happened to write (a file copy
  accepts several times more than fresh reasoning) and carries most of the interval on output
  tok/s. Compare rounds/s for engine speed and tokens per round for drafting; each arm samples
  its own text, so acceptance also differs between repeated runs of one build. The notes give
  each arm's decode seconds per row and per-request completion over decode wall time, which is
  what one stream saw, including other lanes' batching and prefill.
- **Output volume** is sampled, not controlled: the notes give each arm's completion and thinking
  totals and how many turns ran into the thinking budget. A few long turns shift cache
  pressure, batching and wall time, so compare seeds before attributing them to a build.
- **Where cache hits came from** and **cache pressure** (eviction, degradation, spill and
  host/device transfer counters summed from the serve's throughput records) explain the cache
  rows.


## Matched fixed/adaptive DFlash2 replay (native Windows)

`adaptive_replay.py` runs the scored read/edit/compact fixtures against a fixed
DFlash2 control and the same executable with `--adaptive-mtp`. Supply a local
CheckOnly launcher JSON containing `Executable` and `Arguments`, a pinned
public reference, an unused loopback port and an explicit physical KV capacity.
The driver never edits the launcher. Run without other inference or compilation
processes.

```powershell
py -3.11 bench/agentic_ab/adaptive_replay.py `
  --launcher profiles/bench/rtx4090-qwen-roadmap-20261202/launcher.json `
  --reference profiles/bench/rtx4090-qwen-roadmap-20261202/scored-rc2-8g/reference.txt `
  --host-cache-mib 24576 --kv-capacity 196608 --port 18189 --pairs 3 `
  --out profiles/bench/rtx4090-qwen-roadmap-20261202/adaptive-matched-24g
```

The example is for the local 196608-token Huihui profile. Capacity must be at
least the configured logical context and must fit both arms. Automatic
capacity can differ because adaptive graph reservations differ: that is an
auto-budget trade-off, not an isolated comparison of the controller. The
driver verifies the effective startup journal before running tasks, rejects
mismatched engine identities, requires all scored tasks and client/server
request joins to pass, and alternates arm order by seed. It records per-arm
TTFT, queue wait, maximum output gaps, and board-wide GPU samples including
startup. Board samples are not process-only power or VRAM. Keep raw launcher
and request logs local; they can contain sensitive data. This fixture is a
short scored tool-driven workload, not the separate 15-minute real Qwen Code
acceptance gate.


## Matched host-cache budget sweep

`host_cache_replay.py` reuses the same verified startup and scoring path with
fixed DFlash2 in all three arms. It rotates 8192, 12288 and 24576 MiB through
each of the three run positions at a common explicit physical KV capacity.
Use the same launcher and reference arguments as above, `--rounds 3` instead
of `--pairs 3`, omit `--host-cache-mib`, and select a fresh output directory.
It requires all three budgets to start successfully and all requests/tasks to
qualify before reporting a paired wall-time delta against 24576 MiB.
Reserve enough available physical RAM for the largest pinned host budget
plus the runtime and operating system. Do not stop unrelated processes to
make the experiment fit. This bounded fixture cannot establish an optimal
cache size for long-lived sessions with eviction pressure.

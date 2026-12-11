# B5: sequential experiment runner

Run from a Linux checkout with Bash and Python 3 (standard library only):

```bash
bash eval/run_experiment.sh afl jq 3 3600
bash eval/run_experiment.sh hyllfuzz jq 3 3600
bash eval/run_experiment.sh smart jq 3 3600 --methods m1,m2,m3,m4
# Smart ablation with methods 2 and 3 only:
bash eval/run_experiment.sh smart jq 3 3600 --methods m2,m3
```

Each invocation calls the existing `scripts/run_one.sh` once per repetition,
strictly sequentially. It does not import fuzzer modules, implement a fuzzer,
call an LLM itself, compute coverage, or perform statistical analysis. Outputs
are relative to the checkout containing this script, regardless of your current
directory. `--help` is safe and does not start a campaign.

## Preparing an actual experiment

Use the same target configuration and environment for all three groups.
`scripts/targets/<target>.env` supplies the existing seed directory, seed source,
builds, and target arguments; the runner does not generate or substitute seeds.
For jq, the defaults are in `scripts/targets/jq.env` (AFL build under `/subjects`,
repository benchmark seeds, and the instrumented AutoTrace build). Existing
launcher environment variables, including `TARGETS_DIR`, `SUBJECTS_DIR`,
`HYLLFUZZ_DIR`, `AFL_FUZZ`, `PYTHON`, `TARGET_*`, and `SAVE_LLM_IO`, are inherited.
Relative target configuration paths are resolved from the checkout root.

Preflight checks reject unknown targets, invalid positive integer arguments,
invalid methods, missing/non-executable AFL and target binaries, missing seeds
or `run.py`, and missing agent/AutoTrace/autobug/Claude CLI dependencies for LLM
groups. Preflight never runs `claude`. Installation/authentication, usable
instrumentation and native runtime libraries still require machine preparation.
Do not edit target configuration or seeds while a batch is running.

The same launcher controls duration and starts one AFL master for each group.
B5 does not add CPU affinity or change the agent's CPU consumption. Keep machine
allocation and environment consistent; `cores: 1` in upstream metadata is the
configured value, not proof of total CPU usage or affinity enforcement.

## Output and overwrite protection

```text
results/jq/smart/
├── .runner/
│   ├── 01.json                 # B5 status; separate from the shared metadata
│   ├── 01.log                  # launcher stdout/stderr, including early failures
│   ├── 02.json
│   └── 02.log
├── 01/
│   ├── run_meta.json           # written only by run_one.sh
│   ├── queue_times.tsv         # snapshot after all children have exited
│   ├── run_one.log
│   ├── master/queue/ ...
│   └── agent/llm_calls.jsonl   # absent for AFL-only campaigns
└── 02/ ...
```

Repetitions start at `01` and use at least two digits. The entire requested
range is checked before any campaign starts. Any existing output path, including
an empty directory, a dangling symlink, or a previous B5 sidecar, rejects the
batch. Each repetition directory is then created exclusively to close races
with another B5 process. No resume, automatic renumbering, or deletion is done.
Archive previous results explicitly before reusing a range. Preserve timestamps
when moving results (`cp -a` or `tar`).

Sidecars are kept outside repetition directories because `run_one.sh` requires
an empty output directory at startup. They are B5 diagnostics, not a change to
`run_meta.json` or the shared evaluation interface. A typical completed sidecar
has `status: "succeeded"`, `launcher_exit_code: 0`, and `exit_code: 0`. A launcher
failure with code 7 has `status: "failed"` and both codes set to 7. Every attempted
repetition also records its command, actual runner start/end times, and warnings.
The initial status is `running`; an abrupt SIGKILL or machine failure may leave
it there. Never treat that status as a completed evaluation run.

Example console output (paths depend on the checkout):

```text
[B5] starting /path/to/P_project/results/jq/afl/01
[B5] 01: succeeded (exit 0, launcher 0)
[B5] starting /path/to/P_project/results/jq/afl/02
[B5] 02: failed (exit 1, launcher 1)
[B5] starting /path/to/P_project/results/jq/afl/03
[B5] 03: succeeded (exit 0, launcher 0)
```

## Failure and interruption policy

| Situation | Policy | Batch exit |
|---|---|---|
| All requested repetitions succeed | Finish normally | `0` |
| Early fuzzer exit or other individual execution failure | Preserve artifacts and continue subsequent repetitions | `1` |
| Launcher returns `2` (configuration/preflight failure) | Record failure and stop the batch | `1` |
| B5 argument/preflight error, existing output, lock conflict, or setup/storage error | Stop; preserve all existing output | `2` |
| SIGINT / Ctrl+C | Stop current run and skip remaining repetitions | `130` |
| SIGTERM | Stop current run and skip remaining repetitions | `143` |

Raw `launcher_exit_code` is retained separately (negative values mean termination
by a signal in Python's subprocess convention). A successful launcher exit with
missing/corrupt required metadata or unavailable queue data is marked failed;
B5 does not invent the missing data. Repetitions not started have no sidecar.

On interrupt, the supervisor sends SIGTERM to owned descendants, allows five
seconds, then sends SIGKILL to remaining descendants and reaps them. Linux
subreaper support and `/proc` are required because the launcher uses another
process group and descendants can start their own sessions. Cleanup also runs
after normal launcher exit to collect stray children. If a child is stuck in
uninterruptible kernel I/O, cleanup waits and retains the lock instead of
starting a potentially concurrent experiment. SIGKILL of B5 itself or a host
crash cannot be cleaned up by a signal handler.

HyLLfuzz and Smart batches take a nonblocking kernel lock at
`/tmp/p-project-b5-llm-<uid>.lock`. This serializes B5 LLM experiments across
clones and targets for the **same OS user on the same host**. A second batch
fails immediately. AFL-only batches can run alongside a LLM batch with separate
output directories. The lock file remains, but its lock is released at exit;
do not delete it. This cannot coordinate other hosts/users sharing an account,
or direct calls to `scripts/run_one.sh`. Schedule those externally, as required
by the project account rule.

## Metadata and queue timestamps

`run_one.sh` already writes `run_id`, target, fuzzer, repetition, commit,
base fuzzer, model, methods, seed path/source, requested duration, configured
cores, CPU/memory/OS and actual start/end timestamps. B5 checks required field
presence and run identity/duration without rewriting the file. Tests exercise
this writer unchanged using a fake `run.py` for all three groups.

The launcher does not currently create `queue_times.tsv`. B5 creates it after
cleanup on successful, failed and interrupted runs whenever `master/queue`
exists. It contains a `name\tmtime` header and each regular file's basename and
actual `st_mtime_ns` converted to epoch seconds, preserving fractional seconds.
Entries are sorted by filename. Directories (including AFL `.state`) and
symlinks are excluded. Unrepresentable TSV filenames and stat failures generate
warnings; no time is synthesized. An existing snapshot is preserved byte for
byte. A missing queue is reported rather than presented as an empty successful
measurement. An existing empty queue produces only the header. This is a file
time snapshot for B4, not a coverage measurement.

## Unchanged launcher limitations / handoff to A

These issues are reported here, not fixed in `scripts/` or `hyllfuzz/`:

- `run_one.sh` has no INT/TERM traps. An interrupted run can lack final
  `run_meta.json`. B5 preserves available data and records interruption in its
  sidecar; A could add traps that finish cleanup and metadata writing.
- Its preflight checks existence, not executability, and checks `run.py` only
  for non-AFL groups even though all groups invoke it. B5 checks these before
  launching; equivalent checks would improve standalone launcher behavior.
- Its last group cleanup sends TERM without waiting or escalating. B5 waits
  and reaps descendants; standalone launcher cleanup should do likewise.
- `model` is the first logged call's model, or the configured alias if there
  was no call. `sonnet` may therefore remain unresolved; mixed models are not
  summarized. B5 never substitutes a model or price. This retains the existing
  B2 compatibility limitation until resolved IDs are verified upstream.
- `cores` is hard-coded to 1; no CPU affinity is enforced. A should clarify
  allocation/measurement before claiming controlled total CPU usage.
- Missing artifacts before launch can prevent any metadata from being written.
  B5 sidecars preserve the launcher error; absent values remain absent.

## Tests and remaining integration work

```bash
python3 -m unittest discover -s eval/tests -v
bash -n eval/run_experiment.sh
bash eval/run_experiment.sh --help
```

The tests copy B5 into temporary repositories and use a fake `run_one.sh` with
separate job-control groups. They cover all groups, argument/environment/method
forwarding, sequential repeats, output protection and races, partial failures,
configuration failures, exact file mtimes, missing/corrupt artifacts, lock
contention/release, SIGINT/SIGTERM, TERM-resistant children in independent
sessions, and orphan cleanup after normal exit. An additional test uses the
unmodified real launcher with a fully fake `run.py` to verify metadata writing.
No real AFL, agent, AutoTrace, or LLM is executed.

Native Linux/x86-64 integration with built jq/AFL/AutoTrace, actual Claude login,
real agent shutdown/flush and timing, CPU allocation, and B1-B4/B6 consumption
of real results remain to be checked on the experiment machine. Do that only in
an explicitly authorized experiment session. PR #18 and its B1-B3 code are not
part of this branch; official fixtures and shared specifications are unchanged.

## Compatibility review: m5 (2026-12-03)

PR #24 is open/unmerged at review time. B5 accepts explicit `--methods m5` and
combinations such as `--methods m1,m3,m5`, but first checks the local launcher's
known `case "$m"` / `m5) M5=true ;;` parser arm. There is no producer capability
query. Unrecognized launchers fail closed before target preflight, output
creation or any campaign; comments alone do not advertise support. This is a
conservative source-shape check, not proof of arbitrary modified shell behavior.
There is no bypass or automatic launcher update. Approval/merge of #24 remains
outside B5; accepting an argument does not approve that PR.

Defaults remain m1-m4, even with an m5-capable launcher. After every run, B5
compares all recorded method booleans against the requested configuration;
missing m5 means false. A mismatch or nonboolean setting marks the sidecar
failed while preserving the original metadata unchanged. Different method
configurations use the same canonical result paths: a second batch will refuse
existing repetitions. Archive the entire group, including `.runner`, under a
separate campaign root before starting another configuration; never discard
sidecars or overwrite earlier data.

Review tests: 17 existing + 5 new = 22 passing. New cases cover unsupported m5
before launch, m5 alone, m5 combinations/path collisions, default m5 off and
mismatched metadata. Existing lock, signal, descendant cleanup and preservation
tests pass unchanged. Real jq/WSL2/LLM execution remains unverified.

## Parameter provenance

B5's sidecar additionally stores allowlisted explicit PROBE_RULE,
PROBE_QUEUE_SEEDS, M2_IMMEDIATE_VERDICT and TRIM_TRACE environment values,
commit/dirty state and launcher/target-config hashes. Missing values and actual
internal defaults are unknown; environment presence does not prove application.
In particular the reviewed fast-check producer uses a constant queue seed count.
No arbitrary environment dump or credentials are collected.

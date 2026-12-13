# B4: measured cumulative branch coverage (P1)

`coverage.py` replays `master/queue/` through a **GCC-instrumented binary** and
uses gcovr JSON summaries for P1. It never substitutes AFL bitmap occupancy,
`new_edges`, fixture expectations, or inferred values for branch counts. B4 is
independent of the unmerged B1-B3 and B5 branches; it only consumes their file
contracts. Python code uses the standard library (Python 3.10+).

## Requirements and jq command

Use Linux, a matching GCC/gcov pair, gcovr with JSON summary support, and
**bubblewrap (`bwrap`) with working PID/mount/network namespaces**. The external
sandbox is required to guarantee that a target or coverage tool cannot overwrite
the original build. There is no unconfined fallback. This is an explicit runtime
dependency in addition to the measurement tools, not a Python dependency.

The current `benchmark/jq/Dockerfile` defines `/subjects/jq-gcovr` and copies the
instrumented executable to `/subjects/bins/gcovr/jq`. It does not install
bubblewrap. Prepare it on the experiment machine/container before measurement;
this PR does not modify the Dockerfile or change its container privileges.

```bash
python3 eval/coverage.py results/jq/smart/01 /subjects/jq-gcovr

# Explicit paths and arguments; same settings for afl, hyllfuzz and smart:
python3 eval/coverage.py results/jq/smart/01 /subjects/jq-gcovr \
  --binary /subjects/bins/gcovr/jq --args '. @@' \
  --gcovr /path/to/gcovr --gcov /usr/bin/gcov \
  --timeout-sec 10 --gcovr-timeout-sec 120 --interval-sec 60 \
  --output-dir analysis/jq-smart-01
```

The default jq arguments are `. @@`. MuJS uses `@@`. Other file-based targets
need `--args` containing `@@`. Arguments are parsed with `shlex` and passed directly
without a shell. Each `@@` refers to a private copy. For calc, omit `--args`.
Only this profile passes the private copy on stdin with an empty argument vector.
Specify `--binary` for every non-jq target. Target stdout is discarded and
stderr is kept per input. Replay makes no model calls.

The default destination is a sibling of the experiment, e.g.
`results/jq/smart/01-coverage/`. Override it with `--output-dir`. Any existing
destination, including an empty directory or symlink, is rejected. Destinations
inside the experiment or original build are rejected. The experiment's original
files are never modified. No overwrite/resume switch is provided.

## Why the build remains isolated

Changing the current directory or copying a binary alone is insufficient:
libgcov can remember the build's absolute `.gcda` paths. The implementation uses
an independent build copy **mounted at the original absolute path in a private
mount namespace**:

1. Copy the build tree into a fresh temporary workspace, excluding all existing
   `.gcda`, generated `.gcov`/`.gcov.json.gz`, and `.git`. Original `.gcno` files
   remain untouched; copies keep their relative paths beside the new `.gcda`.
2. Start every target and gcovr invocation with a read-only view of `/`, making
   only the temporary workspace and the private build mapping writable. PID
   and network namespaces isolate child lifetime and disable network access.
3. Use the same private copy across every seed and sample in this measurement.
   Embedded compile directories, source paths and gcov's object-directory lookup
   still resolve to the build at its original path, but writes land in the copy.
4. Run gcovr over that mapped build only, with an explicit empty configuration
   file. Measure a zero-covered baseline over all notes before replay. Reject a
   nonzero baseline, absent notes, unmatched `.gcda`, or a nonpositive denominator.
5. Start a new private copy for every independent CLI invocation. No earlier
   run's counters are copied or merged, including existing counters from other
   comparison groups. Remove only B4's own temporary workspace afterward.

`GCOV_PREFIX*` inherited from the caller is removed; this approach does not rely
on a runtime honoring relocation variables. GCC's `GCOV_ERROR_FILE` and
`GCOV_EXIT_AT_ERROR` additionally expose failed profile writes. Read-only mounts
protect the originals even if a runtime ignores those environment variables.
A failed sandbox probe aborts before any target executes.

Internal file symlinks (such as libtool links) are dereferenced into private
files. External links and directory links are rejected rather than silently
following another build/source tree. Keep the build self-contained and do not
rebuild it, change the input archive or run a writer against it during analysis.
The binary and `.gcno` files must come from the same build/compiler. Build trees
with unrelated/stale notes should be rebuilt in a separate clean location;
B4 does not delete or repair them. All notes under the supplied root contribute
to the baseline denominator under gcovr's default branch rules.

The temporary directory must be outside both inputs. Full build copies need
adequate disk space. Sandboxes must be permitted by the Linux host/container;
B4 does not attempt to change host security settings or request root access.

## Final checkpoint without a usable timeline

Use `--final-only` on a closed copy. Verify the run identity, completion,
actual target revision, compiler version, gcov compatibility and build origin
before replay. The manifest records gcov and gcovr versions, instrumented
binary and notes digests, the supplied source revision, arguments and timeouts.
It cannot attest the original compiler or source tree. Keep the build record
separately. Completion timestamps alone cannot prove a successful exit.

Missing TSV or invalid time values require matching AFL start/update bounds,
`paths_total` equal to the full queue size and unique contiguous zero-based
AFL IDs. A present TSV must still enumerate exactly the queue files. Structural
errors stop replay. In this mode B4 orders by ID, leaves seed elapsed times
null and labels the single checkpoint with recorded end minus start. This
labels the closed inventory only. The isolated replay still requires every
input and the same denominator. It rechecks the final inventory, seed,
binary and notes digests before publishing. Preserve originals unchanged.

B6 can use the final count under the existing comparability rules. A lone
checkpoint cannot support P2, time or cost curves. Never substitute bitmap
occupancy for branch coverage. No calc binary or real profile was tested
during readiness checks.

## Time ordering and sampling (without `--final-only`)

- Read only `queue_times.tsv`, with the exact `name<TAB>mtime` header. Use decimal
  arithmetic to preserve fractional epoch seconds, including B5 nanoseconds.
- Subtract the timezone-aware `run_meta.json.start_ts` from each stored mtime.
  `end_ts`, when present, bounds the accepted timestamps. Do not use live queue
  mtimes, the current clock, or planned duration as substitutes.
- Reject duplicates, missing/unlisted files, nonfinite/negative timestamps,
  timestamps before start/after recorded end, unsafe names, symlinks and malformed
  rows. AFL's `.state` directory is ignored. An empty queue is unavailable data,
  not measured zero coverage. Input errors fail the analysis before replay;
  they are not silently dropped to make an apparently complete final result.
- Sort by `(elapsed time, filename)` and replay all seeds at a given time before
  measuring that time. These are **B5-preserved modification times**, not proven
  creation or first-discovery times. Copying originals without their timestamps
  cannot be repaired by inventing a time.
- With `--interval-sec 0` (default), measure every distinct timestamp. With a
  positive interval, measure the first group and later groups at least that far
  from the previous sample. Always measure after the final seed group. Inputs
  between samples are still replayed; cumulative counters are never reset.
- Final elapsed time is the last input's preserved mtime minus start time. B4
  does not invent regular clock ticks or an additional endpoint at planned end.

## Analysis outputs and reliability

Successful output:

```text
analysis/jq-smart-01/
├── coverage.csv
├── gcovr-summary.json          # unchanged final gcovr JSON summary
├── measurement.json           # settings, tool versions, hashes and seed outcomes
├── reports/baseline.json       # measured zero-data denominator, not a time sample
├── reports/sample-000001.json  # actual intermediate gcovr summaries
└── logs/                      # sandbox/tool/seed diagnostics
```

`coverage.csv` columns:

| Column | Meaning |
|---|---|
| `elapsed_sec` | Decimal seconds since recorded run start |
| `branch_covered` | Integer count from the actual gcovr summary |
| `branch_total` | Integer denominator from the actual gcovr summary |
| `branch_percent` | `100 * branch_covered / branch_total`, nine decimal places |
| `seeds_processed` | Inputs attempted up to this timestamp |
| `seeds_with_data` | Inputs accepted with newly written/updated profile data |
| `reliable` | Whether all contributions so far are accounted for |
| `is_final` | Whether this sample follows the final input |

The manifest records the input identity, tool paths/versions, binary/note/input
hashes, arguments, interval, ignored old-profile count, baseline denominator,
and every seed's exit status, timeout, changed profiles and diagnostics.
Preserve identical builds, gcov/gcovr versions, arguments, timeouts and intervals
across all groups/repetitions. There is no group-specific counting logic.

A nonzero normal exit below 128 (e.g. jq rejecting malformed input) is retained
as a warning and accepted **only if profile files were updated**, there was no
gcov runtime error, and gcovr validates the resulting cumulative data. Zero
exit alone does not establish instrumentation. A timeout, signal death (including
bubblewrap's `128 + signal` status), no updated profile, or profile error makes
the final measurement incomplete. Later inputs are still attempted unless the
profile structure or gcovr itself fails.

At each sample, reject corrupt JSON, invalid counts/percentages, missing summary
version, decreasing covered counts or a changed denominator. Baseline notes give
a denominator before any seed executes. A decrease/change is recorded as possible
build/profile/filter inconsistency; the tool never smooths or rewrites it.
Sampling cannot diagnose a transient between samples; use interval 0 for the
most detailed trajectory.

On failure, only `coverage.partial.csv` (if sampling began), raw reports, logs
and `measurement.json` are retained. No `coverage.csv` or final
`gcovr-summary.json` is published. Rows after unknown contributions are labeled
`reliable=false`; no sample row is emitted before any accepted seed exists.
Partial counts are diagnostics, not a complete P1 result. Never pass raw partial
reports to the dashboard as final results. Metadata/input preflight errors may
occur before an output directory is created and are printed on stderr.

Exit codes: `0` complete; `1` failed/incomplete measurement; `2` CLI syntax error;
`130` SIGINT; `143` SIGTERM. Tool timeouts terminate the sandbox and its PID
namespace. B4 retains diagnostics but does not fabricate missing coverage.

## B3 consumption

On PR #18's checkout, explicitly associate a **successful** B4 report:

```bash
python3 dashboard/server.py results/jq/smart/01 \
  --gcov-report results/jq/smart/01=/absolute/path/analysis/jq-smart-01/gcovr-summary.json
```

The final report is gcovr's own JSON, including `gcovr/summary_format_version`,
`branch_covered` and `branch_total`. B4 does not wrap or synthesize it. CSV and
manifest formats are B4 analysis outputs, not new shared producer interfaces.

## Verification and experiment-machine handoff

```bash
python3 -m unittest discover -s eval/tests -v
# Optional tool path for the native integration test:
B4_TEST_GCOVR=/path/to/gcovr python3 -m unittest discover -s eval/tests -v
```

Input/parser tests need Python only. Replay tests use fake instrumented programs
and fake gcovr with the real read-only sandbox. They skip explicitly if namespaces
are unavailable. The native test additionally needs GCC, matching gcov and gcovr;
it compiles a tiny C program, deliberately leaves old counters in the original,
then checks cumulative counts and two independent measurements. No real jq,
fuzzer or LLM is run by this suite.

Verified here: **20 tests passed**, including the native C test, with GCC/gcov
14.2.0 and gcovr 8.9. Native counts were 1/2 after the first distinct input and
2/2 after the second, then 1/2 again in a separate measurement; originals stayed
unchanged. A direct CLI result was also accepted by PR #18's actual `read_run`
consumer. These are tiny-C integration results, **not jq measurements** and not
measurements of the official synthetic fixtures.

Additional compatibility finding: gcovr 5.0 failed to parse GCC/gcov 14.2.0's
`branch ... never executed (fallthrough)` output during the empty baseline.
B4 correctly failed without publishing final CSV/JSON. Do not use
`--gcov-ignore-parse-errors` to hide this. Select a compatible toolchain (8.9 was
verified here), record it, and use the same version across all experiments.
The Ubuntu 22.04 Dockerfile's actual compiler/gcovr pair remains to be tested;
this finding does not assert that its older compiler has the same issue.

Before using the actual jq build on the Linux experiment machine:

```bash
command -v gcc gcov gcovr bwrap
gcc --version
gcov --version
gcovr --version
bwrap --ro-bind / / --proc /proc --unshare-pid --unshare-net -- /bin/true
test -x /subjects/bins/gcovr/jq
rg --files --no-ignore /subjects/jq-gcovr -g '*.gcno'
python3 eval/coverage.py /absolute/path/results/jq/afl/01 /subjects/jq-gcovr \
  --binary /subjects/bins/gcovr/jq --args '. @@' \
  --output-dir /absolute/path/analysis/jq-afl-01
```

Check the binary/note/compiler match, build copy size, internal links, sandbox
permissions, baseline denominator, per-seed flush diagnostics and final summary.
Repeat using the same settings for HyLLfuzz and Smart, and verify originals'
`.gcda`/`.gcno` contents and timestamps remain unchanged. Check B3 association
only after `measurement.json.status` is `complete`. jq runtime libraries, its
actual Docker build, and real experimental output are not validated here.

The legacy `benchmark/shared/run_fuzzer.sh` deletes original counters through
`gcovr -d`, reads live mtimes and parses textual gcovr output. B4 does not call or
modify it. Shared specifications, official fixtures, PR #18, PR #20 and
`hyllfuzz/` remain unchanged. This file contains the B4 handoff instead of editing
shared `STATUS.md`, per the requested `eval/`-only scope.

## B1-B6 compatibility review (2026-12-03)

The 20 existing tests were rerun with GCC/gcov 14.2.0 and gcovr 8.9. A restricted
outer execution sandbox initially skipped nine replay/native tests because
bubblewrap could not write its uid map. Running the same tests outside that
outer restriction, with B4's own read-only mounts and PID/network namespaces
unchanged, passed all 20. No unconfined replay fallback was added. This does not
verify WSL2 Ubuntu 22.04 or jq.

B5 serializes actual `st_mtime_ns` as decimal epoch seconds; B4 preserves those
digits, sorts `(elapsed, filename)` and samples after all same-time seeds.
B3 must consume the final CSV, summary and complete manifest together. A raw
sample JSON is insufficient, even if its counts look valid. B6 already uses
all three artifacts and excludes failed B5 runs separately. A complete B4
measurement describes replay completeness, not proof that the original fuzzing
campaign succeeded; keep B5 sidecars with the archive.

### Unchanged provenance limitation requiring coordination

The manifest records whether each seed timed out, but **does not record configured
`--timeout-sec` or `--gcovr-timeout-sec`**. Two complete measurements made with
different limits can therefore have identical provenance signatures in B6.
No fields were added during this review: agree the additive artifact contract
and corresponding B6 comparison policy before changing either side. Until then,
retain the exact measurement command externally and manually verify equal limits.

### Actual WSL2 machine checklist (not completed here)

- Record Windows/WSL/kernel/Ubuntu versions and confirm WSL2, not WSL1. Run the
  bubblewrap probe above under the intended standard user; verify mount, PID and
  network namespaces. Diagnose host policy with the administrator if it fails;
  do not disable isolation or use an automatic unconfined fallback.
- Install bubblewrap and gcovr; record their versions. Build jq's gcov binary and
  all notes with the same GCC version as the selected gcov. Run the empty-baseline
  and tiny-C tests with that exact pair before trusting jq output. The known
  gcovr 5.0/GCC 14 mismatch is not evidence about Ubuntu's default GCC 11 pair.
- Provide jq's runtime libraries (check `ldd`), complete source/note tree, writable
  private-copy space and a self-contained build without external symlinks. The
  benchmark Dockerfile does not itself install bubblewrap or Claude.
- Keep results/builds on the WSL Linux filesystem for the first validation.
  Confirm queue timestamps survive archive transfer with nanosecond precision;
  do not assume Windows-side copies or `/mnt/c` preserve all metadata.
- Check the final queue mtime against `run_meta.json.end_ts`: the launcher uses
  whole-second end timestamps while B5 preserves fractional file times. A seed
  written in that final fraction can be rejected as outside the interval. Do not
  round or clamp B4 times to hide this; coordinate timestamp precision with A.
- Hash and stat original notes/counters before and after two independent short
  measurements. Confirm no stale coverage is reused, final CSV/JSON agree and
  every accepted seed has profile data. Use only an explicitly authorized real
  experiment session for the jq campaign itself.

## Target-aware arguments (integration worktree)

When `--args` is absent, jq uses `. @@`, MuJS uses `@@`, calc uses stdin, and other targets require
explicit arguments. Non-jq binaries still require `--binary`. A JSON
`--target-config` profile can supply `target`, `binary`, and string `args`;
explicit CLI values win. Target metadata must match the profile. See
`INTEGRATION_UPGRADE.md` for limitations and unverified MuJS build requirements.

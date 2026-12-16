# B6: repeated-experiment statistics and evaluation figures

This CLI reads completed experiment archives and produces tables, statistical
comparisons and two standalone SVG figures. Runtime dependencies are **Python
3.10+ and the standard library only**. It reuses PR #18's `log_reader`, `metrics`
and metadata readers. It neither reimplements token pricing nor imports fuzzer
code. No experiments, replay, gcovr or LLM calls are started.

## Run

Use the integrated B1–B6 checkout. For the submission CSV, queue audit and
the comparison policy, see [FINAL_STUDY.md](FINAL_STUDY.md) and the
[33-run results and reproduction commands](reports/final_b6/README.md).

```bash
python3 eval/stats.py results --output-dir analysis/b6

# Multiple archive roots or explicit completed run directories:
python3 eval/stats.py results/jq/afl/01 results/jq/hyllfuzz/01 \
  results/jq/smart/01 --output-dir analysis/selected

# Associate a B4 directory stored elsewhere; repeat for other runs:
python3 eval/stats.py results --output-dir analysis/b6-external \
  --coverage results/jq/smart/01=/absolute/path/analysis/jq-smart-01

# Explicitly label synthetic input as demonstration data:
python3 eval/stats.py /path/to/synthetic-results --demo \
  --output-dir analysis/demo
```

Root discovery reads `<root>/<target>/<afl|hyllfuzz|smart>/<numeric rep>/`.
B4 output defaults to the sibling `<run_dir>-coverage/`. B5 status defaults to
`<run_dir parent>/.runner/<rep>.json`. Explicit coverage associations match
resolved run paths; duplicate and unused mappings are errors.

Output must be a **new directory outside input roots, runs and B4 reports**.
Existing destinations are refused, including empty directories and symlinks.
All inputs are read-only. There is no overwrite, cleanup or merge operation.
Exit 0 means report generation completed with at least one valid primary
observation; it does not mean either evaluation target was achieved. Exit 1
means unusable inputs/output or no valid primary observations. CLI syntax errors
return 2. Partial availability and exclusions are always in `warnings.txt`.

## Output files

| File | Contents |
|---|---|
| `summary.csv` | Long-form per-run values and group aggregates, metric-specific n, missing values and reasons |
| `statistics.json` | Run validation, conditions, groups, curves, descriptive statistics, U/p/Â12, goals and policies |
| `time_coverage.svg` | Individual P1 trajectories and a fixed-membership mean trajectory |
| `cost_coverage.svg` | Individual estimated cost/P1 trajectories and paired final-mean markers |
| `warnings.txt` | Exclusions, missing fields, condition mismatches and interpretation limits |

CSV, JSON and both figures identify demonstration mode. A blank CSV value or
JSON `null` means unavailable, never numeric zero. Per-run values include C1,
the C2 token categories, total tokens, C3-C6, P3, final P1, call-error rate and
wait fraction. Variance is a **sample variance**, with denominator n-1. It is
null for n=1; all descriptive values except n are null for n=0.

The group `repetitions_found` count includes rejected runs, while every metric
has its own valid n. Missing solved roadblocks leave C6 undefined rather than
creating zero cost per solve. AFL C1/C2/C3/C5 are zero only after valid completed
metadata, baseline methods, no declared LLM model and absent/empty LLM logs are
confirmed. Other agent data in an AFL run invalidates it.

## Validation and grouping

Required run metadata includes identity, target/fuzzer/rep, start/end timestamps,
requested duration, cores, commit, initial seed description, base fuzzer,
machine, model for LLM groups, and boolean m1-m4 settings. A missing m5 key means
false; explicit false is identical. A true m5, or any other changed active
method combination, creates a separate Smart group. Unknown method keys and
nonboolean settings are rejected. Baselines must have all methods disabled.

Runs are partitioned into condition cohorts by target, requested duration,
**actual completed duration**, seed path/source string, commit, machine, cores
and base fuzzer. Default matching is exact: no implicit duration tolerance or inferred
cross-machine equivalence. Differences generate warnings and are not silently
pooled. Small shutdown-time differences can therefore split real batches; this
strict policy is visible in the output instead of hiding them. If a cohort
lacks HyLLfuzz, Smart's two goals explicitly say `undetermined`.

LLM models are separate groups. Cross-model statistical comparisons and goals
are suppressed, while AFL remains a cost-zero/performance baseline. An unknown
model has no inferred price. Aliases such as `sonnet` remain unpriced under the
current B2 contract. Same recorded model strings do not prove that a provider's
mutable alias resolved identically; verify resolved model IDs for real studies.

Validation rules:

- Missing/corrupt metadata, an early end before requested duration, mismatched
  path identity, active Smart methods on a baseline, failed/unfinished B5 status,
  mixed/mismatched logged run IDs or models invalidate the run.
- When present, B5 must report `succeeded`, matching rep, zero runner/launcher
  codes and a completed end timestamp. If absent, the CLI warns and uses completed
  `run_meta.json`; it does not invent a B5 success record.
- Wait time exceeding 5% of actual duration invalidates the run per evaluation
  section 8. Even a readable subset proving that lower bound is sufficient to
  reject the run.
- B1's complete JSONL validation and B2's exact model/price logic determine cost
  availability. Corrupt/missing/partial logs suppress all cost aggregates and
  cumulative cost curves. A separately valid P1 can remain available.
- B4 must have `measurement.json.status == complete`, no manifest errors,
  matching run ID/start timestamp, and consistent final CSV/JSON. Every CSV row
  must be reliable, cumulative, within duration, and use the same positive
  denominator; only the last row may be final. Per-seed diagnostics must be
  complete and accepted. If available locally, the TSV digest is checked.
- B4 provenance includes binary/note hashes, tool versions, arguments, interval
  and denominator. Conflicting provenance within a group excludes its P1
  aggregation. Across groups it suppresses P1 tests/goals and creates separate
  figure panels. It does not invalidate otherwise usable cost samples.
- Repeated run identities within the same condition/configuration group exclude
  every copy, preventing accidental duplicate archives from increasing n.

Synthetic markers (`synthetic: true`, a `fixtures` path component, or
fixture/synthetic descriptions in machine/seed metadata) are excluded by default.
`--demo` allows them but labels **all** output as demonstration. This cannot
automatically detect undeclared synthetic data or prove experimental authenticity.
Even non-demo output is labeled `experimental_archive_unverified` in JSON/CSV.

## Statistical methods and goals

Pairwise comparisons are Smart versus HyLLfuzz (primary), Smart versus AFL and
HyLLfuzz versus AFL (baseline). Different Smart method combinations are not
pooled. Each available metric has descriptive statistics and a pairwise U/p/Â12
entry; primary target judgments use C1 and final P1 separately.

For at least two valid independent repetitions in each group:

1. Compute average ranks for ties, represented internally as doubled integers.
   `u_first` counts first-group wins plus half the ties.
2. If `choose(n+m, n) <= 200000`, enumerate **all label assignments**, including
   multiplicities caused by tied observations. The exact two-sided p-value is
   the fraction whose absolute distance of U from n*m/2 is at least the observed
   distance. No random seed, Monte Carlo approximation or tie-free shortcut is
   used.
3. For larger samples, use the tie-corrected normal variance
   `n*m/12 * (N+1 - sum(t^3-t)/(N*(N-1)))` and a 0.5 continuity correction.
   JSON labels this approximation. All-tied observations yield p=1.
4. `A12 = U_first/(n*m) = P(first > second) + 0.5*P(tie)`. First/second names are
   always recorded. Larger P1/P3 is favorable; lower cost/token/call/wait/error
   quantities is favorable. `favors` states the direction without reversing or
   relabeling Â12 itself. Favorable direction is descriptive, not a causal claim.

With fewer than two observations per side, U/p/Â12 and target judgments are
unavailable. A singleton mean is still shown, but its variance is not invented.
The minimum two is an analysis guard, **not** a change to the planned five
repetitions. Even five repetitions have low power for noninferiority.

For each Smart configuration against compatible HyLLfuzz:

- Cost target: `mean(Smart C1) / mean(HyLLfuzz C1) <= 0.70`.
- Coverage target: `mean(Smart final P1) / mean(HyLLfuzz final P1) >= 0.95`.
- Exact threshold boundaries count as met. Zero baseline means, incompatible
  conditions and insufficient samples return `undetermined`, with a reason.
- Targets are descriptive mean-ratio criteria. A large p-value is **not**
  evidence of equality, equivalence or maintained performance. A failed target
  remains `not_met` even if its test is nonsignificant.

P-values assume independent, exchangeable runs; rep numbers are not treated as
pairs. Comparisons are exploratory and unadjusted for multiplicity. Exclusion
can select an unrepresentative subset; inspect rejected/found/valid counts before
making a scientific claim. P2/P4/P5, crash deduplication and E2 are not inferred
from missing data by this CLI; the requested outputs focus on repeated-run cost,
P1 and the cost/P1 trajectory.

## Figure semantics

**Time/P1:** use only B4's measured branch counts, never AFL bitmap occupancy.
Thin step paths show each run. Thick paths average the previous observed value
at the union of timestamps **only on the intersection of all runs' observed
intervals**. Membership and n remain fixed. There is no linear interpolation,
zero filling before the first sample or extrapolation after the last sample.
No common interval means no mean curve. B4's final timestamp can precede the
actual run end; the figure does not create an extra endpoint.

**Cost/P1:** validate the full log, sort by `ts`, and price each call through the
same B2 `summarize` function. Failed calls and retries count; dict/skip/defer add
no LLM cost. Join call completion timestamps relative to run start with B4
sample times using previous-value steps. The curve is explicitly **estimated**:
log append order differs from `ts`, and exact within-call token/billing timing
is unavailable. A call timestamp outside the completed interval suppresses the
curve while leaving a separately valid B2 final total available.

The final point pairs final run C1 with final P1, including costs after the last
queue timestamp. Large markers are means of paired final endpoints, **not** an
average trajectory on a fabricated common cost grid. Legends show separate
n(C1), n(P1) and paired-curve n. AFL appears as markers at cost zero, not as an
invented LLM cost trajectory. Vertical segments can occur when coverage changes
without an additional recorded call cost. SVG titles, units, legends and text
are self-contained; metadata is XML-escaped.

## Verification and remaining work

```bash
python3 -m unittest discover -s eval/tests -p test_stats.py -v
python3 -m unittest discover -s eval/tests -v
python3 -m unittest discover -s dashboard/tests -v
```

B6 has 33 tests, including hand-checkable U/Â12 answers (separated groups,
conditional permutations with ties, all ties, reversal symmetry), a derived
normal-approximation answer, variance, exact goal boundaries, configuration and
metric exclusions, curve joins, XML validity, overwrite protection and input
non-mutation. With inherited B1-B3 coverage, 72 eval tests and 3 HTTP tests pass.
No SciPy, real LLM call or long-running fuzzing is used.

Tests create explicitly synthetic runs in temporary directories. Official
fixtures remain unchanged; their B2 value is checked against the existing CLI
($0.027426), and no P1 is manufactured for them. The B4 reader was also checked
against an actual tiny-C gcovr CSV/summary/manifest from PR #21. That verifies
artifact format compatibility, **not real jq experiment validity**.

A direct CLI run over 20 synthetic archives generated all five artifacts. Both
SVGs were rendered in headless Chromium and visually checked for labels, units,
legends and the synthetic-data banner. Chromium is a verification tool only;
it is not a runtime dependency.

Real Linux/WSL jq archives remain unverified. Check resolved models, complete
logs, equal experiment conditions and B4 provenance before publication. Existing
B4 manifests do not record replay timeout settings, so B6 warns that equality
cannot be verified. Metadata strings likewise cannot prove seed byte identity,
CPU affinity, power settings or actual independent repetitions.

## PR dependency and merge handoff

This is a dependent Draft PR targeting `feat/eval-dashboard`. Only the three B6
files are added; no existing PR is modified or merged.

1. Review/merge PR #18 (B1-B3) into main first.
2. Retarget this B6 PR to main and reconcile its base after #18 merges. If #18 is
   squash-merged, preserve only the B6 commits when rebasing; check the diff for
   accidental reintroduction of B1-B3 commits.
3. PR #20 (B5) and #21 (B4) can be reviewed independently; both are needed to
   generate the full real-data pipeline. Run integration validation after they
   are available on main.
4. PR #24 remains a separate shared-interface review. If approved, include it
   before generating m5 experiments. B6's absent-m5=false reader compatibility
   does not approve or modify that producer change.
5. Complete real archive validation and review B6 before merging it. Do not
   interpret mock-test success as final experimental validation.

Handoff stays here rather than changing shared `STATUS.md`, respecting the
requested scope. Main and PR #18/#20/#21/#24 are not merged or modified.

## Explicit duration sensitivity analysis

`--duration-tolerance-sec N` groups completed runs by their planned duration
when completion overhead is at most N seconds. Early runs remain invalid. N has
no official default; agree it before interpreting final experiments. Omitting
it preserves strict actual-duration cohorts. Commits remain separate. Runner
parameter overrides also separate cohorts; pilot paths are reported/excluded.

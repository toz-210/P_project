#!/usr/bin/env python3
# Aggregate the per-input outcome TSVs written by tools/llm_input_outcome.py
# (via run_outcome_mujs.sh / outcome_full.sh). Each row is one agent-queue
# input; the "group" column classifies it as exact / incidental / failed:
#   exact      = flipped the branch named in the seed filename (precise success)
#   incidental = AFL imported it (+cov) but it did not flip that branch
#   failed     = neither
#
# Usage: python3 agg_outcome.py [TSV_DIR]
# TSV_DIR defaults to the outcome folder shared via fuzzer_data; the raw TSVs
# are not committed to the repo (data lives in fuzzer_data/measure/outcome/).
#
# NOTE: the original laptop copy pointed at an empty "outcome_full" dir and
# looked for an "outcome/verdict/result/class" column that does not exist, so it
# always printed 0. This version reads the real dir and the real "group" column.
import glob, csv, os, sys, collections

DEFAULT = os.path.expanduser("~/Desktop/fuzzer_data/measure/outcome")
base = sys.argv[1] if len(sys.argv) > 1 else DEFAULT

def agg(prefix):
    c = collections.Counter()
    files = sorted(glob.glob(os.path.join(base, "%s_*.tsv" % prefix)))
    for f in files:
        with open(f, newline="") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                v = (r.get("group") or "").strip()
                if v:
                    c[v] += 1
    return c, len(files)

print("dir:", base)
for grp, pre in [("MuJS smart(M5)", "mujs_smart"), ("MuJS hyllfuzz(baseline)", "mujs_hyllfuzz"),
                 ("jq smart(M5)", "jq_smart"), ("jq hyllfuzz(baseline)", "jq_hyllfuzz")]:
    c, nf = agg(pre)
    tot = sum(c.values())
    if tot == 0:
        print("%-24s files=%d, no data" % (grp, nf))
        continue
    def p(k):
        return "%d (%.1f%%)" % (c.get(k, 0), 100.0 * c.get(k, 0) / tot)
    print("%-24s files=%d inputs=%4d | exact %-14s incidental %-13s failed %s"
          % (grp, nf, tot, p("exact"), p("incidental"), p("failed")))

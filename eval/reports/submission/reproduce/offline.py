"""Compare stored aggregate outcomes only. Never load or run supplied code."""
import csv
import gzip
import json
from pathlib import Path
import sys
import tarfile

archive, root, destination = map(Path, sys.argv[1:])
with tarfile.open(archive) as data:
    def load(name):
        entry = data.getmember("m5_offline_eval/" + name)
        assert entry.isfile() and entry.size < 30_000_000
        stream = data.extractfile(entry)
        if name.endswith(".gz"):
            stream = gzip.GzipFile(fileobj=stream)
        return json.loads(stream.read(60_000_000))

    sample = load("sample.json")
    generated = load("armb_edges.json")
    assert len(sample) == len(generated) == 60
    assert {f"{rep}_{i:06d}" for rep, i in sample} == set(generated)
    rows = []
    for rep in ("01", "02", "03", "04", "05"):
        record = load(f"edges/edges_{rep}.json.gz")
        queued = sorted(record["master"], key=lambda x: x[1])
        original = {int(name.split(",")[0][3:]): set(ids) for name, _, ids in record["agent"]}
        for index, (run, call) in enumerate(sample, 1):
            if run != rep:
                continue
            meta = json.loads((root / "mujs" / "hyllfuzz" / rep / "agent" / "llm_io" /
                               f"call_{call:06d}_meta.json").read_text())
            assert meta["call_id"] == call
            previous = set()
            for _, time, ids in queued:
                if time > meta["end_time"]:
                    break
                previous.update(ids)
            baseline = original[meta["agent_seed_id"]] - previous
            outputs = generated[f"{rep}_{call:06d}"]
            first = set(outputs[0]) - previous if outputs else set()
            combined = set().union(*outputs) - previous
            rows.append([index, len(baseline), len(first), len(combined)])
assert len(rows) == 60
with destination.open("x", encoding="utf-8-sig", newline="") as stream:
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["pair", "baseline_new", "M5_first_new", "M5_all_new"])
    writer.writerows(sorted(rows))
for column in list(zip(*rows))[1:]:
    print("Cases with new edges, sum of within-case counts:", sum(i > 0 for i in column), sum(column))

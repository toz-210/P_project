"""
Unit tests for tools/sandbox_equivalence.py.

Where bubblewrap works (Linux) the real one is used. Elsewhere a fake `bwrap`
that only runs the command after `--` stands in, so the comparison and the
report are tested but not the isolation itself (test_generator.BwrapTest
covers that on Linux).

Run from the repository root:
    python3 -m unittest discover hyllfuzz/agent/tests
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

AGENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, AGENT)
sys.path.insert(0, os.path.join(AGENT, "tools"))

import generator  # noqa: E402
import sandbox_equivalence as eq  # noqa: E402

REAL_BWRAP = generator.sandbox_problem("bwrap") is None

# runs the command after "--" with SANDBOXED=1, like a sandbox that changes nothing else
FAKE_BWRAP = """#!/usr/bin/env python3
import os, sys
argv = sys.argv[sys.argv.index("--") + 1:]
os.environ["SANDBOXED"] = "1"
os.execv(argv[0], argv)
"""

REPEATABLE = """import random
def generate(rng):
    return bytes(rng.randrange(256) for _ in range(rng.randrange(1, 9)))
"""
NOT_REPEATABLE = """import os
def generate(rng):
    return os.urandom(8)
"""
# behaves differently once sandboxed (stands in for a program that used the network)
SANDBOX_SENSITIVE = """import os, socket
def generate(rng):
    if os.environ.get("SANDBOXED"):
        return b"sandboxed"
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=2).close()
        return b"network"
    except OSError:
        return b"no-network"
"""


class EquivalenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.saved = list(generator._bwrap_problem)
        self.addCleanup(lambda: generator._bwrap_problem.__setitem__(slice(None), self.saved))
        if not REAL_BWRAP:
            fake = os.path.join(self.tmp.name, "bwrap")
            with open(fake, "w") as f:
                f.write(FAKE_BWRAP)
            os.chmod(fake, 0o755)
            generator._bwrap_problem[:] = [None]
            p = mock.patch.object(generator.shutil, "which",
                                  side_effect=lambda name: fake if name == "bwrap" else None)
            p.start()
            self.addCleanup(p.stop)
        self.agent = os.path.join(self.tmp.name, "run", "agent")
        for d in ("generators", "queue", "llm_io"):
            os.makedirs(os.path.join(self.agent, d))
        self.next_id = 0

    def add_call(self, call_id, code, queued=None):
        """A saved program, and optionally what the run queued for it."""
        with open(os.path.join(self.agent, "generators", "call_%06d.py" % call_id), "w") as f:
            f.write(f"# roadblock: /src/a.c:{call_id}\n{code}")
        if queued is None:
            return
        ids = []
        for data in queued:
            name = "id:%06d,+src+a.c:%d,0" % (self.next_id, call_id)
            with open(os.path.join(self.agent, "queue", name), "wb") as f:
                f.write(data)
            ids.append(self.next_id)
            self.next_id += 1
        with open(os.path.join(self.agent, "llm_io", "call_%06d_meta.json" % call_id), "w") as f:
            json.dump({"call_id": call_id, "agent_seed_id": ids[0], "agent_seed_ids": ids}, f)

    def run_tool(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = eq.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_program_text_drops_only_the_saved_header(self):
        path = os.path.join(self.tmp.name, "p.py")
        with open(path, "w") as f:
            f.write("# roadblock: /src/a.c:1\ndef generate(rng):\n    return b'x'\n")
        self.assertEqual(eq.program_text(path), "def generate(rng):\n    return b'x'\n")

    def test_repeatable_program_is_the_same_and_matches_the_queue(self):
        expected = generator.run_program(REPEATABLE, sandbox="none")
        self.add_call(1, REPEATABLE, queued=expected)
        code, out, _ = self.run_tool("--queue", os.path.join(self.tmp.name, "run"))
        self.assertEqual(code, 0)
        self.assertIn("same 1 (of 1)", out)

    def test_each_verdict(self):
        self.add_call(1, REPEATABLE)
        self.add_call(2, NOT_REPEATABLE)
        self.add_call(3, REPEATABLE, queued=[b"something else"])
        if not REAL_BWRAP:
            self.add_call(4, SANDBOX_SENSITIVE)
        tsv = os.path.join(self.tmp.name, "out.tsv")
        code, out, _ = self.run_tool("--queue", "--tsv", tsv, os.path.join(self.tmp.name, "run"))
        with open(tsv) as f:
            verdicts = [line.split("\t")[1] for line in f.read().splitlines()[1:]]
        if REAL_BWRAP:
            self.assertEqual(verdicts, ["same", "not_repeatable", "queue_mismatch"])
            self.assertEqual(code, 0)
        else:
            self.assertEqual(verdicts, ["same", "not_repeatable", "queue_mismatch", "differs"])
            self.assertEqual(code, 1)
            self.assertIn("differs: ", out)

    def test_without_bubblewrap_nothing_is_compared(self):
        generator._bwrap_problem[:] = ["bubblewrap (bwrap) is not installed"]
        self.add_call(1, REPEATABLE)
        code, out, err = self.run_tool(os.path.join(self.tmp.name, "run"))
        self.assertEqual(code, 2)
        self.assertIn("cannot compare", err)

    def test_missing_folder_warns_and_ends(self):
        code, _, err = self.run_tool(os.path.join(self.tmp.name, "nothing"))
        self.assertEqual(code, 0)
        self.assertIn("warning", err)


if __name__ == "__main__":
    unittest.main()

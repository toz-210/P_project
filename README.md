# Hyllfuzz Artifact

Hyllfuzz is a hybrid fuzzer that combines greybox fuzzing with LLM-based concolic execution to maximize code coverage. In Hyllfuzz, the LLM-based concolic execution engine is designed as a plug-in that seamlessingly integrates with greybox fuzzers, without requiring any modifications to their source code. The seed corpus of the greybox fuzzer serves as the only bridge between the greybox fuzzer and the LLM-based concolic execution engine. 

## Smart Fuzzer (team fork)

This repository is a modified HyLLfuzz (Meng et al.) that lowers LLM call cost
while keeping branch coverage. The fuzzer lives in `hyllfuzz/`; the evaluation
tools and read-only dashboard live in `eval/` and `dashboard/`. The full,
step-by-step setup guide (Korean) is `project_docs/install.md`.

### Platform support

| Component | Linux x86-64 | Windows | macOS / ARM |
| --- | --- | --- | --- |
| Fuzzer (`afl` / `hyllfuzz` / `smart`) | yes | WSL2 Ubuntu 22.04 | no — AutoTrace/e9patch are x86-64 Linux only |
| Evaluation + dashboard (Python 3, stdlib only) | yes | yes | yes |

The fuzzer cannot run natively on macOS or ARM. Windows users run it inside
WSL2 Ubuntu 22.04 (the same environment as our experiment laptop). The
evaluation/dashboard side is pure Python 3.10+ and runs on any OS, so results
can be analyzed and viewed on macOS or Windows.

### One-command setup (Ubuntu 22.04 / WSL2)

```bash
git clone <this-repo> ~/P_project && cd ~/P_project
scripts/install.sh        # system deps + build AFL/AutoBug + build jq + unit tests + 5-min smoke run
```

`scripts/install.sh --help` lists options (`--target mujs|calc`, `--gcovr`,
`--no-smoke`, `--skip-apt`, ...). In WSL2, keep the repository under `~/` (not
`/mnt/c/`), or AFL will be very slow.

### Run the fuzzer (one comparison group at a time)

```bash
scripts/run_one.sh afl      jq results/jq/afl/t00      300
scripts/run_one.sh hyllfuzz jq results/jq/hyllfuzz/t00 300
SAVE_LLM_IO=1 scripts/run_one.sh smart jq results/jq/smart/t00 300 --methods m5
```

`hyllfuzz` and `smart` need the Claude CLI (`claude`) logged in; see
`project_docs/install.md` section 5. The full experiment uses `14400` (4 h).

### Evaluation + dashboard (any OS with Python 3.10+)

```bash
python3 -m unittest discover eval/tests           # evaluation tool tests
python3 -m dashboard.server --results-root results  # then open http://127.0.0.1:3000
```

See `eval/README.md` and `dashboard/README.md` for details.

## Folder structure

```
Hyllfuzz-Artifact/
├── hyllfuzz/                 # Source code of Hyllfuzz
│   ├── Agent/                # LLM-based concolic execution engine
│   ├── run.py                # Entry script for running Hyllfuzz
│   ├── run-subject.sh        # Script for running Hyllfuzz on a specific subject
│   └── other files           # Source code of AFL
├── benchmark/                # Dockerfiles and scripts for reproducing paper results
│   ├── each_subject/         # Dockerfile for building benchmark programs
│   ├── shared/               # Fuzzing seeds and the execution script
│   ├── build_all.sh          # Build docker images for benchmark subjects
│   └── run_all.sh            # Launch docker containers to run experiments
├── README.md                 # Project documentation
└── LICENSE                   # License information
```

## Citing Hyllfuzz

If you use this code in your scientific work, please cite the paper as follows:

```
@article{hyllfuzz,
  title={Large language model assisted hybrid fuzzing},
  author={Meng, Ruijie and Duck, Gregory J and Roychoudhury, Abhik},
  journal={arXiv preprint arXiv:2412.15931},
  year={2024}
}
```

## 1. Setup and Usage

### 1.1. Build Hyllfuzz

In the `hyllfuzz` directory of artifact, build AFL and LLM-based concolic execution as follows:

```bash
make && cd llvm_mode && make && cd .. \
&& cd agent/AutoBug && ./build.sh
```

### 1.2. Instrument Subject under Test

Hyllfuzz requires two different instumentations. The first is inherited from the originial AFL (e.g., `afl-clang-fast`) for collecting code coverage. The second is from LLM-based concolic execution for tracing execution statements. The instrumentation steps for the second one are as follows:

```bash
a. Compile the subject with the debugging option (e.g., using `-g`).
b. cd agent/AutoBug && ./AutoTrace instrument <path-to-binary>
```

### 1.3. Start Fuzzing

Use the `run.py` script under `hyllfuzz` to start fuzzing. You need to (1) provide an OpenAI API key, and (2) configure the required fuzzing parameters (e.g., fuzzing seeds and subject arguments) via command-line options. Example commands for concrete execution are shown in `run-subject.sh`. The command is like:

```bash
OPENAI_API_KEY=<OPENAI_API_KEY> ./run-subject.sh
```

## 2. Run Experiments

To run the experiments outlined in the paper, we encapsulated the build and execution steps into scipts. 

### 2.1. Build Docker Image

In the `benchmark` directory,

```bash
./build_all.sh <subject_name>
```

### 2.2. Start Fuzzing

```bash
OPENAI_API_KEY=<OPENAI_API_KEY> ./run_all.sh <fuzzing_instances> <time> <subject>
```

After fuzzing completes, the coverage results can be found in `coverage.csv` under the `output` directory. 

## 3. License

This artifact has been released under the GNU Public License (GPL) Version 3. See the `LICENSE` file for more information.
# reas

Master's thesis at Vilnius University. It asks how well LLMs decide whether a first-order formula is valid when they must prove their answer. The model replies with a [Lean 4](https://lean-lang.org/) proof or a finite countermodel, Lean checks it, and a wrong answer never counts. The models are compared with the provers [Vampire](https://github.com/vprover/vampire) and [E](https://github.com/eprover/eprover) on [FOLIO](https://huggingface.co/datasets/yale-nlp/FOLIO) and [TPTP](https://tptp.org/TPTP/) problems.

```mermaid
flowchart LR
    P[Problem with a known answer] --> T[TPTP file]
    P --> L[Lean statement, proof left open]
    T --> V[Vampire and E]
    L --> M1[Model, verdict mode]
    L --> M2[Model, proof mode]
    M2 --> C{Lean check}
    C -- rejected, with the checker's message --> M2
    C -- accepted --> A[Checked answer]
    V --> R[Compare solved problems, time and cost]
    M1 --> R
    A --> R
```

What came out, on 220 TPTP problems:

- The models are slower than the provers, but with 15 minutes and 32000 output tokens Gemini 4 Carbon solves more problems than Vampire, 189 against 182.
- Vampire, E and Carbon together solve 203 problems. The two provers alone solve 195.
- DeepSeek Flash, fine-tuned on 712 of its own accepted answers, solves 139 problems instead of 123.
- On 37 TPTP problems that nobody has solved, Carbon writes 19 proofs that Lean accepts. All of them use one contradiction in the axioms of these problems, explained in [`data/unsettled/geo004`](data/unsettled/geo004).

<details>
<summary><b>Charts</b></summary>

Problems solved within 15 minutes, out of 220, with the models in proof mode at an output limit of 32000 tokens.

```mermaid
xychart-beta
    x-axis ["Vampire", "E", "Carbon", "Kimi", "DeepSeek Flash", "Gemma"]
    y-axis "Problems solved" 0 --> 220
    bar [182, 93, 189, 174, 154, 29]
```

Problems solved within 15 minutes when systems run side by side and the first checked answer counts.

```mermaid
xychart-beta
    x-axis ["Vampire", "Vampire and E", "with DeepSeek Flash", "with Kimi", "with Carbon"]
    y-axis "Problems solved" 170 --> 210
    bar [182, 195, 199, 201, 203]
```

</details>

<details>
<summary><b>Install</b></summary>

| Tool | Version | How to get it |
|------|---------|---------------|
| [uv](https://docs.astral.sh/uv/) | any | see its site, it installs Python and the packages |
| [Lean 4](https://lean-lang.org/) | the one in [`lean-toolchain`](lean-toolchain) | through [elan](https://github.com/leanprover/elan) |
| [Vampire](https://github.com/vprover/vampire), [E](https://github.com/eprover/eprover), [Mace4](https://www.cs.unm.edu/~mccune/prover9/) | the ones in [`install-provers.sh`](scripts/install-provers.sh) | that script builds them |
| [TPTP](https://tptp.org/TPTP/) | v10.0.0 | only to build the problem sets again |
| TeX Live with XeLaTeX and `latexmk` | any | only to build the thesis |

```sh
uv sync
curl https://elan.lean-lang.org/elan-init.sh -sSf | sh
elan toolchain install "$(cat lean-toolchain)"
scripts/install-provers.sh        # into ~/.local/bin, or pass another directory
```

`lean`, `vampire`, `eprover`, `mace4` and `tptp_to_ladr` must be on `PATH`.

The problem sets and all runs of the thesis are already in [`data/`](data). To build the problem sets again, unpack `TPTP-v10.0.0.tgz` from [tptp.org](https://tptp.org/TPTP/) so that `data/raw/tptp/TPTP-v10.0.0/Problems` exists. FOLIO downloads itself on first use.

</details>

<details>
<summary><b>Keys</b></summary>

Copy [`.env.example`](.env.example) to `.env` and fill in what you use. `.env` is not tracked by git.

| Variable | Needed for |
|----------|------------|
| `OPENROUTER_API_KEY` | every model, through [OpenRouter](https://openrouter.ai/) |
| `FIREWORKS_API_KEY`, `FIREWORKS_ACCOUNT` | training and serving the fine-tuned model on [Fireworks](https://fireworks.ai/) |
| `FIREWORKS_DEPLOYMENT` | the deployment that serves the fine-tuned model |
| `OPENROUTER_BASE_URL`, `OPENROUTER_MODEL_IDS` | another OpenAI-compatible endpoint and its model names (`alias=id,...`) |
| `HPC_USER`, `HPC_HOST`, `HPC_REPO`, `HPC_KEY` | the cluster |

</details>

<details>
<summary><b>Run</b></summary>

```sh
uv run reas build-dataset --suite folio           # build the FOLIO set
uv run reas build-dataset --suite tptp            # build the TPTP suite
uv run reas build-dataset --suite unsettled       # build the set of unsolved TPTP problems
uv run reas build-train                           # build the training pool
uv run reas run-atp --suite tptp --sweep          # Vampire and E at every time limit
uv run reas run-llm --suite tptp --model gemini-4-carbon --mode hybrid   # a model, checked by Lean
uv run reas report                                # tables, plots and numbers for the thesis
make check                                        # ruff, mypy, pytest
make -C docs                                      # thesis: docs/.build/magistrinis.pdf
make -C docs slides                               # slides: docs/.build/slides.pdf
```

Suites: `folio`, `tptp`, `unsettled`, `train`. Modes: `verdict` (the model only answers) and `hybrid` (proof or countermodel, checked by Lean, up to five attempts).

| What | Where |
|------|-------|
| Problem sets | `data/<suite>/formulas.jsonl` |
| Prover results | `data/<suite>/atp/` |
| Model runs, one line per attempt | `data/<suite>/runs/<model>_<mode>.jsonl` |
| Tables, plots and numbers | `docs/generated/` |

`--max-output-tokens 32000` raises the output limit from 16000, and `--tag l32` stores such a run as `<model>_<mode>_l32.jsonl`. Every command lists its options with `--help`. Defaults are in [`config.py`](src/reas/config.py), model names in [`client.py`](src/reas/llm/client.py).

</details>

<details>
<summary><b>Fine-tuning</b></summary>

Build the training data, one accepted answer per solved pool problem. The 712 examples of the thesis are in [`data/train/sft.jsonl`](data/train/sft.jsonl).

```sh
uv run reas export-sft --model <model>,<model> --out data/train/sft/pool.jsonl
```

Train a LoRA adapter of DeepSeek V4.1 Flash on Fireworks. `--dry-run` only writes the plan with the cost estimate. The run of the thesis is in [`fireworks/runs/flash41-pool`](fireworks/runs/flash41-pool).

```sh
uv run fireworks/train.py --data data/train/sft/pool.jsonl --run-dir fireworks/runs/<name> --epochs 1
```

Promote the checkpoint to a model on Fireworks, then evaluate it. The script starts a deployment, runs every quoted `run-llm` call on it at once and deletes the deployment when they finish. A deployment costs money while it exists, so check afterwards that it is gone.

```sh
scripts/fireworks-eval.sh flash41-sft-pool <deployment> deepseek-v4.1-flash-pool-tuned \
    "--suite tptp --mode hybrid" \
    "--suite tptp --mode verdict"
```

</details>

<details>
<summary><b>Cluster</b></summary>

The long prover runs and the repeated Lean checks use a Slurm cluster. The defaults are those of the VU MIF HPC (`hpc.mif.vu.lt`, partition `main`, 48-core nodes). Without a cluster the commands under Run do the same on one machine.

Set it up once:

1. Get an account and check that `ssh <user>@hpc.mif.vu.lt` logs in with your SSH key.
2. Put the login into `.env` as `HPC_USER`. `HPC_HOST`, `HPC_REPO` and `HPC_KEY` change the host, the remote folder (default `/scratch/lustre/home/$HPC_USER/reas`) and the SSH key.
3. Run `hpc/submit.sh hpc/setup.sbatch`. It installs uv, Lean and the provers on the cluster.

For another cluster also change the `#SBATCH` lines in [`hpc/`](hpc).

[`submit.sh`](hpc/submit.sh) copies the repository to the cluster, submits the job, shows its log and copies the results back into `data/`. Ctrl+C only stops the log, `--no-wait` submits and returns, `--time HH:MM:SS` changes the time limit.

```sh
hpc/submit.sh hpc/provers.sbatch tptp     # Vampire and E at every time limit
hpc/submit.sh hpc/verify.sbatch tptp      # check every accepted answer again
hpc/submit.sh hpc/fixups.sbatch           # run E again where a run ended without a status
hpc/submit.sh hpc/pool_twins.sbatch       # the countermodel search for the training pool
```

</details>

<details>
<summary><b>Layout</b></summary>

- [`src/reas/`](src/reas) - experiment code
- [`tests/`](tests) - tests
- [`data/`](data) - problem sets, prover results and model runs
- [`docs/`](docs) - thesis and slides in LaTeX
- [`fireworks/`](fireworks) - training script and the training run of the thesis
- [`hpc/`](hpc) - Slurm jobs
- [`scripts/`](scripts) - prover install, Fireworks evaluation, check of the TPTP contradiction
- [`lean/`](lean) - a Lean file with every allowed tactic, used by the tests

</details>

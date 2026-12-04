# Core LM Benchmark

[Как запустить бенчмарк — инструкция на русском](docs/START_RU.md)

Core LM runs Qwen on real WikiText, measures how much smaller its saved
attention cache gets, and counts how often the next-token prediction stays
the same after the cache is restored.

## Run your first benchmark in a browser

You need a GitHub account. GitHub supplies the Linux machine, downloads Qwen
and runs the benchmark. This works from Windows, macOS or Linux.

1. [Create your own copy on GitHub](https://github.com/ALLPROTO/core-lm-benchmark/fork).
   Sign in if asked, keep the defaults and select **Create fork**. If you already
   have a fork, open it. Your username should appear before the repository name.
2. Open **Actions** in your copy. On a phone, look under **More**. If GitHub
   asks, enable workflows.
3. In the **Workflows** list, choose **Real Qwen Linux CPU Regression**. On a
   phone, tap the icon to the left of **All workflows** (labelled **Open Actions**)
   to show the list. Click **Run workflow**, leave the branch on `main`, then
   confirm with the second **Run workflow** button.
4. Open the new row marked **Manually run** with your username. Refresh if the
   row hasn't appeared yet. When it finishes, scroll down on **Summary** to
   **Qwen · Linux CPU** for the verdict, cache sizes and matching predictions.
   Download the full result under **Artifacts**.

If you see **Summary** and a run number while looking for the run button,
you opened a past run. Return to **Actions** in your fork and select the
workflow from the menu in step 3.
For a first look, [open a completed Linux run](https://github.com/ALLPROTO/core-lm-benchmark/actions/runs/47002947646#summary-143900945836). If only **Success** is visible, sign in to see the measurements.
To measure your own computer, use the [local launch instructions](#choose-your-platform).

First time here? Tell us which step stopped you or which numbers you found
in your own summary. [Share first-run feedback in the public thread](https://github.com/ALLPROTO/core-lm-benchmark/issues/44).

In the published v15 Qwen run, the saved containers occupied **18,344,733
bytes** versus **37,650,432 bytes** for dense BF16 on the same inputs. The most
likely next token agreed at **1,019 of 1,024 positions** after restoration.
The [v15 release](https://github.com/ALLPROTO/core-lm-benchmark/releases/tag/corelm-portfolio-v15)
includes the evidence archive and the full reproduction instructions.

For independent human replication, follow the separate
[attestation and recording procedure](docs/INDEPENDENT_REPLICATION.md).

<!-- corelm-portfolio-presentation-v1:start -->
## Verified real-model demo

![Core LM benchmark result](https://github.com/ALLPROTO/core-lm-benchmark/releases/download/corelm-portfolio-v15/corelm-portfolio-v15-demo-poster.png)

[Watch the complete demo video](https://github.com/ALLPROTO/core-lm-benchmark/releases/download/corelm-portfolio-v15/corelm-portfolio-v15-demo.mp4)

This presentation was recorded from SSH-signed release source [`d3782b887cc07bee8074cccab79981c6d21767c6`](https://github.com/ALLPROTO/core-lm-benchmark/commit/d3782b887cc07bee8074cccab79981c6d21767c6) at annotated tag [`corelm-portfolio-v15`](https://github.com/ALLPROTO/core-lm-benchmark/releases/tag/corelm-portfolio-v15). It is an `AUTHOR_SELECTED_PUBLIC_VALIDATION_REGRESSION` on pinned public data, classified as `AUTOMATED_PRESENTATION_NOT_MACHINE_EVIDENCE`. Signed result and evidence files—not the pixels—support the metrics. Automated checks found no configured violation; semantic pixel privacy and independent review are not claimed. This presentation-only successor does not alter the released source or evidence and is **not** a blind/generalization result, model-weight-compression result, or independent human replication.
<!-- corelm-portfolio-presentation-v1:end -->

[![Linux](https://github.com/ALLPROTO/core-lm-benchmark/actions/workflows/verify-linux.yml/badge.svg)](https://github.com/ALLPROTO/core-lm-benchmark/actions/workflows/verify-linux.yml)
[![macOS](https://github.com/ALLPROTO/core-lm-benchmark/actions/workflows/verify-macos.yml/badge.svg)](https://github.com/ALLPROTO/core-lm-benchmark/actions/workflows/verify-macos.yml)

What a reviewer can inspect:

- a [native SwiftUI application](platforms/macos/README.md) running real Qwen
  on Apple MPS;
- a [Linux CPU path](platforms/linux/README.md) that retains containers and
  per-token evidence;
- a [causal-LM compatibility inventory](docs/MODEL_COMPATIBILITY.md) that
  inspects local model metadata without loading weights or claiming evidence;
- [producer, parser, Swift verifier, standard-library verifier, and fresh
  real-model replay boundaries](docs/ARCHITECTURE.md); and
- a [cross-model diagnostic](https://github.com/ALLPROTO/core-lm-cross-model-lab)
  that preserves a real Pythia behavioral **FAIL** instead of hiding it.

Current measurements are fixed-public-data engineering regressions. They are
not weight compression, a blind/generalization result, or a state-of-the-art
claim. The unrun
[Blind V1 draft](https://github.com/ALLPROTO/core-lm-cross-model-lab/pull/5)
missed its registered checkpoint and is retained only as a transparent
development record; it cannot be frozen or launched late. Any future blind
experiment requires a new suite ID and a fully shifted timeline. See the
[engineering case study](docs/ENGINEERING_CASE_STUDY.md) for a five-part code
tour and ownership boundary. The measurable
[portfolio readiness boundary](docs/PORTFOLIO_READINESS.md) is tracked
separately from future scientific completion.

The repository has two active platform targets and one read-only compatibility
contour:

| Contour | Deliverable | Compute path |
|---|---|---|
| macOS | Native SwiftUI application | Apple MPS |
| Linux | Command-line regression and raw evidence | x86_64 CPU |
| Beacon | Immutable-tag integrity verifier | No model or data execution |

## Choose your platform

For Apple Silicon with macOS 14+ and Swift 6, or Ubuntu 24.04 x86_64,
open Terminal and paste this block. Allow 8 GB of memory and at least 6 GiB
of free disk space. The first run downloads the model and its environment.

```sh
git clone https://github.com/ALLPROTO/core-lm-benchmark.git
cd core-lm-benchmark
./corelm start
```

The launcher detects the platform, prepares Python and runs the benchmark.
For host prerequisites, result files and recovery, see the [quickstart](docs/QUICKSTART.md).
To inspect a saved run, [verify the published archive](docs/QUICKSTART.md#verify-the-published-qwen-archive-without-a-gpu).
The [Qwen and Pythia case study](docs/QWEN_PYTHIA_CASE_STUDY.md) explains how to read the measurements.

### macOS application

The proof needs a signed-in desktop session. It builds `dist/CoreLMBenchmark.app`,
runs Qwen on Apple MPS and independently replays all 1,024 decisions.
Local ad-hoc signing lets you run this build without paying for Apple notarization.

Build without starting the full proof:

```sh
./corelm macos build
open dist/CoreLMBenchmark.app
```

For a visual full-system walkthrough with manual Verify, Model Inventory,
Build, Full Proof, and Open App buttons, plus live real-Qwen layer progress
and verified code inside the benchmark window:

```sh
./corelm macos operator
```

See the [interactive full-system demo guide](docs/SYSTEM_DEMO.md). This is a
manual developer surface, not a replacement for the immutable V15 evidence or
its automated presentation contract.

List the closed multi-model metadata adapters, or inspect one private local
`config.json`, without loading a model:

```sh
./corelm models list
./corelm models inspect-config /absolute/private/path/config.json
```

Known Qwen2, Llama/SmolLM2, Mistral, GPT-NeoX, GPT-2, OPT, and Gemma metadata
layouts are admission candidates only. The exact Qwen profile remains the only
registered evidence model; this command produces no model execution, metric,
or PASS claim.

To diagnose Mac setup separately, prepare Python 3.12.13 and then check the host.
The bootstrap downloads the
fixed `astral-sh/python-build-standalone` archive and verifies SHA-256
`62aeee6161d57303a71a138b75fd5cc6fb8c89c4b1d9c7f0a052d89fa0b6652b`:

```sh
./corelm macos bootstrap
./corelm macos doctor
```

Prepare a hash-checked wheelhouse and model cache for later offline proofs:

```sh
./corelm macos prepare-offline
CORELM_OFFLINE=1 \
CORELM_WHEELHOUSE="$HOME/.cache/corelm/macos/wheelhouse" \
  ./corelm macos proof
```

See [the macOS guide](platforms/macos/README.md) and the detailed
[build-and-verify walkthrough](platforms/macos/BUILD_AND_VERIFY.md).

### Linux CPU regression

The Linux path builds a separate CPU-only, hash-locked runtime, verifies the
same pinned model and real validation data, retains 192 containers and 1,024
token decisions, and runs the independent raw-evidence verifier. It is a
regression on already-public validation input, not a new blind or held-out
claim. See [the Linux guide](platforms/linux/README.md) and the
[recorded public VM run](platforms/linux/RECORDED_RUN_2026-08-01.md).

## Real-data policy

Every supported current `./corelm` benchmark, application proof, model
evaluation, and scientific-evidence run uses the pinned pretrained Qwen model
on registered real WikiText input. Synthetic, generated, toy, or mocked input
is rejected from current metrics, evidence, PASS/FAIL claims, and publication
results. Deterministic fixtures are permitted only in isolated parser,
security, unit, and protocol-control tests; their outputs never enter a current
evidence or result directory.

The old supported synthetic suite entrypoint `BenchmarkCore/run_suite.py`, its
115 result pairs, verifier, schema, paper source, and PDF are absent from the
default branch. Their immutable historical bytes remain available only in the
published
[`voidtoken-v5-paper-v5`](https://github.com/ALLPROTO/core-lm-benchmark/releases/tag/voidtoken-v5-paper-v5)
tag. One frozen compatibility source, `BenchmarkCore/corelm_benchmark.py`, must
remain byte-identical at its registered path because it is part of the
published implementation hash. Current v5 macOS/Linux runs
do not import or package it. Evidence verification does not execute it; it
hashes its registered path and bytes. Documented workflows execute it only for
historical-pilot reproduction and an isolated compatibility unit test. The
frozen file still contains a dormant, directly invocable historical synthetic
CLI; it is unsupported and its output cannot be accepted as current evidence.

## Verified reference results

| Evaluation | Predictions | Compression vs BF16 | Delta NLL | Top-1 agreement | Verdict |
|---|---:|---:|---:|---:|---|
| Registered prospective holdout | 4,096 | 2.053291x | -0.000061 | 99.3896% | **PASS** |
| Native macOS integration | 1,024 | 2.052384x | -0.00000849 | 99.5117% | **PASS** |
| Linux CPU regression | 1,024 | 2.052389x | +0.00002232 | 99.6094% | **PASS** |

The macOS and Linux integration rows use fixed public validation blocks
64-71. They demonstrate repeatability of the application, codec, retained
evidence, and verifiers; they are not blind samples or new generalization
evidence. CPU and Apple MPS values need not be bit-identical.

These measurements cover one pinned Qwen revision, registered WikiText-2
windows, canonical BF16 prefill KV cache, teacher-forced replay, and the stated
devices. They do not claim weight compression, free-running generation
quality, latency, throughput, arbitrary-model transfer, or state of the art.

## Closed beacon experiment archive

The separately preregistered selected-window experiment is frozen under the
immutable release
[`corelm-beacon-heldout-v1`](https://github.com/ALLPROTO/core-lm-benchmark/releases/tag/corelm-beacon-heldout-v1).
Its tag commit is `0a9c0dd3ec6eee00d4029e6393e6f9fef96c5c44`, and the exact
NIST pulse is `2026-08-02T18:00:00.000Z`. Its registered completion deadline
was `2026-08-04T18:00:00.000Z`. The one recorded attempt completed at
`2026-08-02T18:18:20Z` and is public at evidence commit
[`85c2add1799652a818873a04310b75821728da11`](https://github.com/ALLPROTO/core-lm-benchmark/commit/85c2add1799652a818873a04310b75821728da11)
and release
[`corelm-beacon-heldout-v1-evidence`](https://github.com/ALLPROTO/core-lm-benchmark/releases/tag/corelm-beacon-heldout-v1-evidence).
The public operator checklist adds a stricter, non-normative not-before time
of `2026-08-02T18:15:00.000Z`.

The terminal scientific verdict is **PASS**: 2.054324081x compression,
+0.000159341 nat/token delta NLL, and 99.4140625% top-1 agreement across 4,096
predictions. The read-only independent audit
[`30771472012`](https://github.com/ALLPROTO/core-lm-benchmark/actions/runs/30771472012)
recomputed the registered selection and verdict without loading a model,
fetching NIST again, or creating another scientific attempt. The evidence tag
is lightweight and the evidence commit has no Git signature, so it is not an
author-signed supply-chain anchor. The historical red macOS jobs were caused
by a Swift test-fixture path error, while Python-core and supply-chain passed.
See the [evidence and CI report](docs/BEACON_EVIDENCE_REPORT.md).

The one-shot window is closed and this suite must not be executed or revived.
The [launch runbook](docs/BEACON_LAUNCH_RUNBOOK.md) is retained as historical
protocol documentation only. Any future experiment needs a new suite identity,
new preregistration, and a new deadline; it cannot reuse this tag or pulse.

The evolving branch exposes only a read-only Git-object integrity check:

```sh
./corelm beacon verify-tag
```

## Codec source provenance

The exact codec source used by the cross-model development control is bound by
the SSH-signed annotated tag `corelm-codec-source-2e8d3b-v1`. Verification
requires no author secret. The tag target predates `signing/`, so its durable
trust anchor is the byte-identical public key and policy from the signed lab
tag or future immutable evidence bundle; [`signing/`](signing/README.md) is a
current-`main` convenience copy. This provenance tag is non-scientific and
does not replace benchmark or beacon evidence. The end-to-end two-repository
reproduction guide lives in
[`core-lm-cross-model-lab/REPRODUCE.md`](https://github.com/ALLPROTO/core-lm-cross-model-lab/blob/main/REPRODUCE.md).

## Repository map

- `platforms/macos/` — native application, Swift tests, and macOS scripts.
- `platforms/linux/` — CPU runtime and real-Qwen regression scripts.
- `platforms/beacon/` — read-only boundary for the immutable tagged protocol.
- `RealLLM/` — shared pinned model, codec, protocols, and verifiers.
- `Tests/` — Python unit, protocol, evidence, and security gates.
- `security/` and `schemas/` — independent validation and contracts.
- `app-real-llm-evidence/` and `real-llm-v5-*` — registered real-data records.
- `publication/` — current paper, submission source, and archive tooling.
- `signing/` — public SSH source-provenance key and offline verification policy.
- `docs/` — architecture, results, limitations, and maintainer records.

Run the lightweight repository gates with:

```sh
./corelm verify
```

The command automatically reuses the current platform's already-built locked
runtime. Before that runtime exists, provide an exact Python 3.12.13 test
environment with `PYTHON_BIN=/absolute/path/to/python`.

## Documentation

- [Documentation index](docs/README.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Build and verify on macOS](platforms/macos/BUILD_AND_VERIFY.md)
- [Independent clean-clone replication](docs/INDEPENDENT_REPLICATION.md)
- [Recorded real Qwen run on Linux](platforms/linux/RECORDED_RUN_2026-08-01.md)
- [Results](docs/RESULTS.md)
- [Limitations](docs/LIMITATIONS.md)
- [Security policy](SECURITY.md)
- [Publication reproducibility](publication/reproducibility/README.md)

## Citation and license

Citation metadata is in `CITATION.cff`. Author:
[Ivan Tyshchenko](https://orcid.org/0009-0000-7935-6090).

The software is released under the MIT License. The paper and submission source
retain their stated distribution terms.

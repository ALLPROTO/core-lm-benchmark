# macOS application

## Run your first benchmark

Use an Apple Silicon Mac with macOS 14 or newer, Swift 6 or newer, 8 GB
unified memory, 6 GiB free disk space, and a signed-in desktop session.
Run this command from the root of a clean Git clone.

```sh
./corelm start
```

Setup installs the pinned Python 3.12.13 and builds the native SwiftUI
application, `dist/CoreLMBenchmark.app`, with a local ad-hoc signature.
The app runs Qwen on Apple MPS using public WikiText validation blocks 64–71.
A separate verifier checks the saved cache and replays the model. The local
build works without an Apple developer account, paid certificate, or notarization.

Find the new run under
`~/Library/Application Support/CoreLMBenchmark/real-llm-results/`.
Its `validation-064-071.json` contains the compression ratio, top-1
agreement and change in NLL. The `proof-reports/` folder holds the
verification reports. [Быстрый старт на русском](../../docs/START_RU.md).

## Run individual stages

You can run setup, diagnostics and the proof separately.

```sh
./corelm macos bootstrap
./corelm macos doctor
./corelm macos proof
```

Use these commands to build and open the application manually after setup.

```sh
./corelm macos build
open dist/CoreLMBenchmark.app
```

Use `./corelm macos prepare-offline` to prepare assets for offline use.

Launch the source-only Operator Control Center when manual buttons and a
visual, full-system walkthrough are useful:

```sh
./corelm macos operator
```

The Operator exposes only fixed Verify Repository, Model Inventory, Build App,
Full System Proof, and Open Built App actions. Model Inventory lists closed
metadata-only causal-LM adapters without loading weights. The normal benchmark window shows strict
hash-chained progress from the real offline Qwen/MPS worker and a read-only
excerpt of the verified code for the most recently confirmed stage. See
[Interactive full-system demo](../../docs/SYSTEM_DEMO.md) for the exact
meaning and evidence boundary.

`App/` and `Tests/` are macOS-only Swift sources. The scripts in `scripts/`
are internal platform entrypoints; ordinary users should invoke them through
`./corelm` from the repository root.

The macOS runtime, wheelhouse, model assets, and proof runtimes live only under
`~/.cache/corelm/macos/`. They do not share writable paths with Linux or the
immutable beacon checkout.
These current-platform cache paths must not be substituted for the historical
`~/.cache/corelm-app-runtime` and `~/.cache/corelm-model-assets` paths used by
the detached beacon tag.

See [Build and verify](BUILD_AND_VERIFY.md) for the complete fresh-clone,
offline, safety, and troubleshooting workflow.

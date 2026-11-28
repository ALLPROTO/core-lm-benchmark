# The same KV-cache profile behaved differently on Qwen and Pythia

Restoring a compressed KV cache changed the most likely next token at **4 of 1,024 positions for Qwen** and **257 of 1,024 for Pythia**. In both cases the saved cache occupied about 49% of the dense BF16 reference. If you're evaluating a cache format before a rollout, those results answer two separate questions. How much space will the saved cache take, and how far do predictions move after restoration? [Published Linux results](https://github.com/ALLPROTO/core-lm-cross-model-lab/blob/b03888d603cff144194c21296f7084e23a02e85b/RESULTS.md#L3-L30)

## One profile, two outcomes

In the August 2, 2026 Linux CPU run, the Core LM cross-model lab used the same Qwen-derived VoidToken v5 profile across four pinned models. The two rows below compare Qwen2.5-0.5B, the control, with Pythia-410M-deduped, one of the models used to test transfer. Each model used its own tokenizer on the public WikiText-2 validation split. The lab selected blocks 64–71 and scored 128 next-token decisions per block. Both cache paths received the known continuation tokens, so each decision compares the same position within the same model. [Linux run](https://github.com/ALLPROTO/core-lm-cross-model-lab/actions/runs/30750087812), [protocol and model revisions](https://github.com/ALLPROTO/core-lm-cross-model-lab/blob/6731c6d203f9a3ceafbcc82d64cfcc11a15386e5/README.md#L3-L61)

| Model | Dense BF16 bytes | Saved VTL5 bytes (derived) | Compression | Top-1 agreement | ΔNLL (nat/token) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5-0.5B | 37,650,432 | 18,344,717 | 2.0524× | 1,020 / 1,024 (99.61%) | +0.000002146 |
| Pythia-410M-deduped | 301,203,456 | 146,244,962 | 2.0596× | 767 / 1,024 (74.90%) | +0.270073175 |

Compression divides the dense BF16 prefill bytes by the bytes in all 192 saved VTL5 containers, including headers, metadata, scales and codes. The table reconstructs the historical byte counts from the pinned cache dimensions and the published ratios. At nine decimal places, each ratio allows exactly one integer saved byte count. [Published ratios](https://github.com/ALLPROTO/core-lm-cross-model-lab/blob/b03888d603cff144194c21296f7084e23a02e85b/RESULTS.md#L3-L30), [verifier’s byte accounting](https://github.com/ALLPROTO/core-lm-cross-model-lab/blob/6731c6d203f9a3ceafbcc82d64cfcc11a15386e5/verify_run.py#L230-L235)

Top-1 agreement is the fraction of decisions where the two cache paths ranked the same token first. ΔNLL is the change in average negative log-likelihood of the known next token. A positive value means the average log loss increased after restoration. [Metric calculation](https://github.com/ALLPROTO/core-lm-cross-model-lab/blob/6731c6d203f9a3ceafbcc82d64cfcc11a15386e5/verify_run.py#L304-L339)

## What this means for a rollout

The lab’s diagnostic thresholds were at least 2× compression, at least 99% top-1 agreement and a ΔNLL of at most +0.01 nat/token. Qwen cleared all three. Pythia met the size threshold and missed both prediction thresholds. The Pythia job verified the saved evidence successfully and recorded a diagnostic **FAIL**. With those thresholds as a rollout gate, the Pythia result calls for investigating the restored predictions before deploying that profile. [Diagnostic thresholds](https://github.com/ALLPROTO/core-lm-cross-model-lab/blob/6731c6d203f9a3ceafbcc82d64cfcc11a15386e5/README.md#L24-L61), [full result matrix](https://github.com/ALLPROTO/core-lm-cross-model-lab/blob/b03888d603cff144194c21296f7084e23a02e85b/RESULTS.md#L3-L30)

The ratios describe bytes on disk, and the prediction metrics describe fixed, teacher-forced windows. For a service rollout, use the deployed model and representative inputs to compare the baseline and restored paths. GPU memory, time to first token and free-running generation quality require measurements of their own. [Scope of the experiment](https://github.com/ALLPROTO/core-lm-cross-model-lab/blob/b03888d603cff144194c21296f7084e23a02e85b/RESULTS.md#L115-L123)

## Verify the released Qwen evidence without a GPU

The historical Linux workflow archives expired on August 16, 2026. The lab still publishes their SHA-256 digests and the recorded results. The downloadable v15 archive below contains a **separate Qwen demo run** recorded on August 10. With Git, curl and Python 3.12, you can verify its saved containers and recompute the metrics from the retained token records. The check uses Python’s standard library and downloads no model weights. [Historical artifact record](https://github.com/ALLPROTO/core-lm-cross-model-lab/blob/b03888d603cff144194c21296f7084e23a02e85b/RESULTS.md#L33-L60), [v15 release](https://github.com/ALLPROTO/core-lm-benchmark/releases/tag/corelm-portfolio-v15)

```sh
(
  set -eu
  proof="$(mktemp -d "${TMPDIR:-/tmp}/corelm-qwen.XXXXXX")"
  git clone --quiet --depth 1 --branch main --single-branch \
    https://github.com/ALLPROTO/core-lm-benchmark.git "$proof/source"
  git -C "$proof/source" rev-parse HEAD

  release="https://github.com/ALLPROTO/core-lm-benchmark/releases/download/corelm-portfolio-v15"
  curl --fail --silent --show-error --location \
    "$release/corelm-portfolio-v15-demo-evidence.tar.gz" \
    --output "$proof/qwen.tar.gz"

  python3.12 -I -S -B - "$proof" <<'PY'
import hashlib
import json
import subprocess
import sys
import tarfile
from pathlib import Path

proof = Path(sys.argv[1])
archive = proof / "qwen.tar.gz"
expected = "106633a5d83a62ce9d00c4c40b4f2d77d205dc96c2c6ed2b293c7b485466af9a"
with archive.open("rb") as stream:
    if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
        raise SystemExit("Qwen archive SHA-256 mismatch")
with tarfile.open(archive, "r:gz") as bundle:
    bundle.extractall(path=proof, filter="data")

run = proof / "run"
verifier = proof / "source/security/verify_primary_evidence.py"
subprocess.run(
    [sys.executable, "-I", "-S", "-B", str(verifier), str(run)], check=True
)
result = json.loads((run / "validation-064-071.json").read_text(encoding="utf-8"))
metrics = result["aggregates"][0]
total = metrics["predictionTokens"]
matched = round(metrics["top1Agreement"] * total)
print(f"VTL5 / BF16 bytes: {metrics['encodedFileBytes']:,} / {metrics['denseBF16Bytes']:,}")
print(f"Compression: {metrics['compressionRatioVsBF16']:.4f}x")
print(f"Top-1 agreement: {matched:,}/{total:,} ({matched / total:.2%})")
print(f"Delta NLL: {metrics['deltaNLLNatPerToken']:+.12f} nat/token")
PY
)
```

On Apple Silicon with Python 3.12.13 and benchmark `main` at `a82bff2f26ee04bc6dbec1e8fa37c9b4ef4be5be`, the command produced the following output after printing the commit. [Pinned Quickstart with the release-matched verifier](https://raw.githubusercontent.com/ALLPROTO/core-lm-benchmark/a82bff2f26ee04bc6dbec1e8fa37c9b4ef4be5be/docs/QUICKSTART.md)

```text
PRIMARY EVIDENCE PASS: 192 raw containers and 1024 token decisions independently agree.
VTL5 / BF16 bytes: 18,344,733 / 37,650,432
Compression: 2.0524x
Top-1 agreement: 1,019/1,024 (99.51%)
Delta NLL: -0.000008459810 nat/token
```

The verification ties those figures to the files and measurements in the v15 archive. The original demo ran inference on Apple MPS. The CPU-only check above replays the evidence verification, so it can be run on a machine without an accelerator. [Release reproduction guide](https://github.com/ALLPROTO/core-lm-benchmark/releases/download/corelm-portfolio-v15/REPRODUCE-corelm-portfolio-v15.md)

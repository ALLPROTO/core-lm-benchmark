"""Format an already verified Qwen run for GitHub Actions or a local terminal."""

import argparse

import json
import sys
from pathlib import Path


def summarize(run: Path, *, terminal=False, macos_verdict=None) -> str:
    def load(name):
        return json.loads((run / name).read_text(encoding="utf-8"))

    def count(value):
        if type(value) is not int or value < 0:
            raise ValueError("invalid count")
        return value

    result = load("validation-064-071.json")
    aggregate, = result["aggregates"]
    if macos_verdict is None:
        manifest = load("run-manifest.json")
        verdict = manifest["metricVerdict"]
        if manifest["resultSHA256"] != result["resultSHA256"]:
            raise ValueError("inconsistent result digest")
        expected_tokens = count(manifest["predictionTokens"])
    elif terminal and result["environment"]["device"] == "mps":
        # The macOS proof checks the actual app receipt and performs an independent
        # replay before calling this formatter. It has no Linux run manifest.
        verdict = macos_verdict
        expected_tokens = 1024
    else:
        raise ValueError("expected a verified macOS terminal result")
    if verdict not in ("PASS", "FAIL") or aggregate["pass"] is not (verdict == "PASS"):
        raise ValueError("inconsistent metric verdict")

    # The aggregate has a fraction but no integer top-1 count. Use the block
    # records so the number presented to the tester is never a rounded estimate.
    matches = total = 0
    for row in result["records"]:
        n, agreed = count(row["predictionTokens"]), count(row["top1AgreementCount"])
        if agreed > n:
            raise ValueError("invalid block agreement")
        total += n
        matches += agreed
    if not total or total != aggregate["predictionTokens"] or total != expected_tokens:
        raise ValueError("inconsistent prediction count")
    encoded = count(aggregate["encodedFileBytes"])
    dense = count(aggregate["denseBF16Bytes"])
    if not encoded or not dense:
        raise ValueError("missing cache size")

    if terminal:
        return (
            f"Metric verdict / Вердикт по метрикам  {verdict}\n"
            f"Saved cache / Сохранённый кэш  BF16 {dense:,} B → Core LM {encoded:,} B\n"
            f"Matching next-token predictions / Совпавшие предсказания  {matches:,} / {total:,}"
        )
    return (
        f"**Metric verdict / Вердикт по метрикам** `{verdict}`\n\n"
        "| Measurement / Показатель | Result / Результат |\n"
        "| --- | ---: |\n"
        f"| Saved KV cache / Сжатый KV-кэш | {encoded:,} B |\n"
        f"| Dense BF16 cache / Исходный KV-кэш | {dense:,} B |\n"
        f"| Matching next-token predictions / Совпавшие предсказания | {matches:,} / {total:,} |\n\n"
        "Cache sizes are serialized bytes. / Указан размер сохранённого кэша в байтах."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--terminal", action="store_true")
    parser.add_argument("--macos-verdict", choices=["PASS", "FAIL"])
    args = parser.parse_args()
    try:
        print(summarize(args.run, terminal=args.terminal, macos_verdict=args.macos_verdict))
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(f"Could not read the verified run for its summary ({type(error).__name__}).")

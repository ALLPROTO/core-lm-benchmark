"""Format the results of an already verified Linux Qwen regression for GitHub Actions."""

import json
import sys
from pathlib import Path


def summarize(run: Path) -> str:
    def load(name):
        return json.loads((run / name).read_text(encoding="utf-8"))

    def count(value):
        if type(value) is not int or value < 0:
            raise ValueError("invalid count")
        return value

    manifest = load("run-manifest.json")
    result = load("validation-064-071.json")
    aggregate, = result["aggregates"]
    verdict = manifest["metricVerdict"]
    if (verdict not in ("PASS", "FAIL")
            or aggregate["pass"] is not (verdict == "PASS")
            or manifest["resultSHA256"] != result["resultSHA256"]):
        raise ValueError("inconsistent result or verdict")

    # The aggregate has a fraction but no integer top-1 count. Use the block
    # records so the number presented to the tester is never a rounded estimate.
    matches = total = 0
    for row in result["records"]:
        n, agreed = count(row["predictionTokens"]), count(row["top1AgreementCount"])
        if agreed > n:
            raise ValueError("invalid block agreement")
        total += n
        matches += agreed
    if not total or total != aggregate["predictionTokens"] or total != manifest["predictionTokens"]:
        raise ValueError("inconsistent prediction count")
    encoded = count(aggregate["encodedFileBytes"])
    dense = count(aggregate["denseBF16Bytes"])
    if not encoded or not dense:
        raise ValueError("missing cache size")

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
    try:
        print(summarize(Path(sys.argv[1])))
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(f"Could not read the verified run for its summary ({type(error).__name__}).")

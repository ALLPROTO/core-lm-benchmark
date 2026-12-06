# Core LM: KV-cache compression

This branch keeps the KV-cache codecs and the reproducible, CPU-only Qwen validation run. It excludes Drafts, native app interfaces, demos, publication assets and frozen experiment tooling. Historical evidence and tooling remain at the [original snapshot](https://github.com/ALLPROTO/core-lm-benchmark/tree/bca7df3f3b9fce156624cb05bbb16297eb1fb0e3).

- `RealLLM/codecs.py`: packed group-quantization baseline.
- `RealLLM/voidtoken_v5.py`: VoidToken V5 encoder, decoder and serialized format.
- `RealLLM/develop_voidtoken_v5.py`: evaluates the codec on a pinned Qwen model.
- `security/verify_primary_evidence.py`: verifies the saved containers and result metadata independently from the runner.
- `BenchmarkCore/`: preserved historical compatibility source, not a Linux runtime entry point.

## Verify the codecs

With Python and NumPy installed, run the isolated unit tests from the repository root:

```sh
python -B -m unittest discover -s Tests -v
```

These tests verify codec behavior; they do not measure model quality, memory or speed.

## Run the real-model regression

Use a clean checkout on Ubuntu 24.04 x86-64, with internet access for the first setup.

```sh
./corelm linux bootstrap
./corelm linux doctor
./corelm linux run
```

Alternatively run **Real Qwen Linux CPU Regression** in GitHub Actions. The run uses Qwen2.5-0.5B on public WikiText validation blocks 64–71, candidate 32. The result is a regression check, not a held-out or beacon experiment. It records serialized bytes versus dense BF16, next-token agreement and NLL change. A smaller saved cache does not by itself establish lower peak VRAM or faster generation.

На этой ветке оставлены код сжатия KV-кэша, тесты кодеков и проверяемый CPU-прогон Qwen. Для запуска используйте команды выше. Результат показывает размер сохранённого кэша и совпадение предсказаний; это не замер экономии VRAM или скорости.

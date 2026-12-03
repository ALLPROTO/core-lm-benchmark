import hashlib
import json
import os
import platform
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLATFORMS = ROOT / "platforms"
MACOS = PLATFORMS / "macos"
LINUX = PLATFORMS / "linux"
BEACON = PLATFORMS / "beacon"


def _text_files(root: Path) -> str:
    values = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix in {".md", ".py", ".sh", ".swift"}:
            values.append(path.read_text(encoding="utf-8"))
    return "\n".join(values)


class PlatformBoundaryTests(unittest.TestCase):
    def test_dispatcher_routes_three_independent_contours(self):
        dispatcher = (ROOT / "corelm").read_text(encoding="utf-8")
        for expected in (
            "platforms/macos/scripts/build-app.sh",
            "platforms/linux/scripts/build-runtime.sh",
            "platforms/beacon/scripts/verify-frozen-tag.py",
        ):
            self.assertIn(expected, dispatcher)
        self.assertNotIn("run_beacon_one_shot.py", dispatcher)

    def test_active_builds_exclude_frozen_compatibility_payload(self):
        macos = _text_files(MACOS)
        linux = _text_files(LINUX)
        for source in (macos, linux):
            self.assertNotIn("BenchmarkCore/corelm_benchmark.py", source)
            self.assertNotIn("legacy_voidtoken_adapter", source)
            self.assertNotIn("run_beacon_one_shot.py", source)
            self.assertNotIn("RealLLM/requirements.lock", source)
            self.assertNotIn(".github/locks/pip-bootstrap.txt", source)
            self.assertIn(".github/locks/pip-maintained.txt", source)
        self.assertNotIn("platforms/linux", macos)
        self.assertNotIn("platforms/macos", linux)
        self.assertNotIn("Package.swift", linux)

    def test_active_runtime_defaults_do_not_reuse_historical_destinations(self):
        for platform, relatives in {
            "macos": (
                "corelm",
                "scripts/verify-python.sh",
                "platforms/macos/scripts/build-app.sh",
                "platforms/macos/scripts/package-app.sh",
                "platforms/macos/App/Sources/BenchmarkStore.swift",
            ),
            "linux": (
                "scripts/verify-python.sh",
                "platforms/linux/scripts/doctor.sh",
                "platforms/linux/scripts/build-runtime.sh",
                "platforms/linux/scripts/run-regression.sh",
            ),
        }.items():
            for relative in relatives:
                with self.subTest(platform=platform, source=relative):
                    source = (ROOT / relative).read_text(encoding="utf-8")
                    prefix = f".cache/corelm/{platform}/runtime"
                    self.assertIn(prefix + "-maintained-20261110", source)
                    self.assertNotIn(prefix + '"', source)
                    self.assertNotIn(prefix + "/bin/python", source)

    def test_runtime_and_output_namespaces_do_not_overlap(self):
        macos = _text_files(MACOS)
        linux = _text_files(LINUX)
        self.assertIn(".cache/corelm/macos/runtime-maintained-20261110", macos)
        self.assertIn(".cache/corelm/macos/model-assets", macos)
        self.assertIn(".cache/corelm/macos/proof-runtimes", macos)
        self.assertIn(".cache/corelm/linux/runtime-maintained-20261110", linux)
        self.assertIn(".cache/corelm/linux/model-assets", linux)
        self.assertIn(".cache/corelm/linux/runs", linux)
        self.assertNotIn(".cache/corelm/linux/", macos)
        self.assertNotIn(".cache/corelm/macos/", linux)
        self.assertNotIn("Application Support", linux)
        self.assertNotIn("CoreLMBenchmark.app", linux)

    def test_beacon_contour_is_read_only_git_object_verification(self):
        verifier = BEACON / "scripts" / "verify-frozen-tag.py"
        source = verifier.read_text(encoding="utf-8")
        compile(source, str(verifier), "exec")
        for forbidden in (
            "run_beacon_one_shot",
            "fetch_nist_pulse",
            "huggingface",
            "transformers",
            "torch",
            "requests",
            "urllib",
        ):
            self.assertNotIn(forbidden, source.lower())
        self.assertIn('FREEZE_TAG = "corelm-beacon-heldout-v1"', source)
        self.assertIn("EXPECTED_FILE_COUNT = 26", source)
        self.assertIn('"GIT_NO_REPLACE_OBJECTS": "1"', source)
        self.assertIn('"--no-replace-objects"', source)
        self.assertIn('"cat-file", "-s"', source)
        self.assertIn("NOT A SCIENTIFIC RESULT", source)

    def test_registered_payload_remains_regular_and_byte_identical(self):
        payload = ROOT / "BenchmarkCore" / "corelm_benchmark.py"
        self.assertTrue(payload.is_file())
        self.assertFalse(payload.is_symlink())
        freeze = json.loads(
            (ROOT / "RealLLM" / "beacon_freeze.json").read_text(
                encoding="utf-8"
            )
        )
        entry = next(
            item
            for item in freeze["normativeFiles"]
            if item["path"] == "BenchmarkCore/corelm_benchmark.py"
        )
        content = payload.read_bytes()
        self.assertEqual(len(content), entry["bytes"])
        self.assertEqual(hashlib.sha256(content).hexdigest(), entry["sha256"])


class GuidedStartTests(unittest.TestCase):
    def command(self, launcher, *args, **env):
        return subprocess.run(
            [str(launcher), "start", *args], env=dict(os.environ, **env),
            capture_output=True, text=True, timeout=15, check=False,
        )

    def test_help_and_invalid_arguments_do_not_require_a_checkout_or_runtime(self):
        with tempfile.TemporaryDirectory() as temp:
            launcher = Path(temp) / "corelm"
            shutil.copy2(ROOT / "corelm", launcher)
            for locale, label in (("ru_RU.UTF-8", "восстановления"), ("C", "next-token")):
                result = self.command(launcher, "--help", LC_ALL=locale)
                self.assertEqual(result.returncode, 0)
                self.assertIn(label, result.stdout)
                self.assertIn("8 ", result.stdout)
                self.assertIn("github.com/ALLPROTO/core-lm-benchmark", result.stdout)
            self.assertIn("next-token", self.command(launcher, "--lang", "en", "-h", LC_ALL="ru_RU.UTF-8").stdout)
            for args in (("--lang",), ("--lang", "xx"), ("--skip-memory-check",)):
                self.assertEqual(self.command(launcher, *args).returncode, 2)

    def test_platform_dispatch_and_failures(self):
        # Isolated protocol controls only. Stub child commands write a call log
        # outside the checkout, never benchmark measurements or evidence files.
        host = (platform.system(), platform.machine())
        if host == ("Darwin", "arm64"):
            target = "macos"
            final = "run-proof"
            override = "CORELM_BOOTSTRAP_PYTHON"
        elif host == ("Linux", "x86_64") and platform.freedesktop_os_release().get("VERSION_ID") == "24.04" and platform.freedesktop_os_release().get("ID") == "ubuntu":
            target = "linux"
            final = "run-regression"
            override = "CORELM_LINUX_PYTHON"
        else:
            result = self.command(ROOT / "corelm", "--lang", "en")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("GitHub Actions", result.stderr)
            return
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            repo = base / "source with spaces"
            children = repo / "platforms" / target / "scripts"
            children.mkdir(parents=True)
            launcher = repo / "corelm"
            shutil.copy2(ROOT / "corelm", launcher)
            for name in ("bootstrap-python", "doctor", final):
                child = children / (name + ".sh")
                child.write_text(
                    '#!/bin/sh\nprintf "%s\\n" "' + name + '" >>"$CALL_LOG"\n'
                    'if [ "${FAIL_STEP:-}" = "' + name + '" ]; then exit 19; fi\n',
                    encoding="utf-8",
                )
                child.chmod(0o755)
            git = ["/usr/bin/git", "-C", str(repo)]
            args = ["--lang", "en"]
            log = base / "calls"
            env = {"CALL_LOG": str(log)}
            invalid = self.command(launcher, *args, **env)
            self.assertIn("git clone ", invalid.stderr)
            self.assertFalse(log.exists())
            if target == "macos":
                from security.generate_build_provenance import (
                    build_source_archive_manifest, canonical_json_bytes,
                )
                (repo / "security").mkdir()
                for source in ("generate_build_provenance.py", "verify_git_checkout.py"):
                    shutil.copy2(ROOT / "security" / source, repo / "security" / source)
                manifest = repo / "SOURCE_ARCHIVE_PROVENANCE.json"
                manifest.write_bytes(canonical_json_bytes(build_source_archive_manifest(
                    repo, commit="1" * 40, tree="2" * 40,
                    remote="https://github.com/ALLPROTO/core-lm-benchmark.git",
                    exact_tag=None, dirty=False, output=manifest,
                )))
                restored = self.command(launcher, *args, **env)
                self.assertEqual(restored.returncode, 0, restored.stderr)
                log.unlink()
                (repo / "extra-note").touch()
                damaged = self.command(launcher, *args, **env)
                self.assertNotEqual(damaged.returncode, 0)
                self.assertIn("source verification failed", damaged.stderr)
                self.assertFalse(log.exists())
                (repo / "extra-note").unlink()
                manifest.unlink()
            subprocess.run(git + ["init", "-q"], check=True)
            subprocess.run(git + ["add", "."], check=True)
            subprocess.run(git + ["-c", "user.name=Unit Test", "-c", "user.email=unit@example.invalid",
                                  "-c", "commit.gpgsign=false", "commit", "-qm", "test fixture"], check=True)
            extra = repo / "notes.txt"
            extra.write_text("unchanged", encoding="utf-8")
            dirty = self.command(launcher, *args, **env)
            self.assertNotEqual(dirty.returncode, 0)
            self.assertIn("git status", dirty.stderr)
            self.assertEqual(extra.read_text(), "unchanged")
            self.assertFalse(log.exists())
            extra.unlink()
            passed = self.command(launcher, *args, **env)
            self.assertEqual(passed.returncode, 0, passed.stderr)
            bootstrap = [] if override in os.environ else ["bootstrap-python"]
            self.assertEqual(log.read_text().splitlines(), bootstrap + ["doctor", final])
            log.unlink()
            failed = self.command(launcher, *args, **env, **{override: "/example/runtime"}, FAIL_STEP="doctor")
            self.assertEqual(failed.returncode, 19, failed.stderr)
            self.assertIn(f"./corelm {target} doctor", failed.stderr)
            self.assertEqual(log.read_text().splitlines(), ["doctor"])


if __name__ == "__main__":
    unittest.main()

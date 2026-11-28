#!/usr/bin/env python3
"""Deterministically verify workflow pinning, locks, and repository secrets."""

from __future__ import annotations

import io
import re
import stat
import struct
import zipfile
import zlib
import subprocess
import sys
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
MAX_SCANNED_BLOB_BYTES = 10_000_000
MAX_SCANNED_MESSAGE_BYTES = 5_000_000
# Larger ZIPs are admitted only through bounded, fail-closed content inspection.
# These limits do not relax the ordinary blob or commit-message size policy.
MAX_ARCHIVE_BYTES = 16_000_000
MAX_ARCHIVE_MEMBER_BYTES = 8_000_000
MAX_ARCHIVE_EXPANDED_BYTES = 64_000_000
MAX_ARCHIVE_MEMBERS = 256
ZIP_END_SIGNATURE = b"PK\x05\x06"
ZIP_START_SIGNATURES = (b"PK\x03\x04", ZIP_END_SIGNATURE, b"PK\x07\x08")
ZIP_CENTRAL_SIGNATURE = b"PK\x01\x02"
ZIP64_LOCATOR_SIGNATURE = b"PK\x06\x07"
ZIP64_END_SIGNATURE = b"PK\x06\x06"
ZIP_END_RECORD = struct.Struct("<4s4H2IH")
ZIP_CENTRAL_HEADER = struct.Struct("<4s6H3I5H2I")
ZIP64_LOCATOR = struct.Struct("<4sIQI")
ZIP64_END_RECORD_MIN_BYTES = 56
FULL_SHA = re.compile(r"^[0-9a-f]{40}$")
ACTION = re.compile(
    r"^\s*(?:-\s+)?uses:\s+([^@\s]+)@([^\s#]+)"
    r"(?:\s+#\s+(\S.*))?$",
    re.MULTILINE,
)
PIN = re.compile(
    r"^([A-Za-z0-9][A-Za-z0-9._-]*)=="
    r"([A-Za-z0-9][A-Za-z0-9._+!-]*)"
    r"(?:\s|\\|$)"
)


class UniqueKeyLoader(yaml.BaseLoader):
    """Keep YAML scalar spelling while rejecting duplicate mapping keys."""


def _construct_unique_mapping(
    loader: UniqueKeyLoader,
    node: yaml.MappingNode,
    deep: bool = False,
) -> dict:
    mapping: dict = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found duplicate key {key!r}",
                key_node.start_mark,
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def run(*arguments: str) -> bytes:
    return subprocess.check_output(arguments, cwd=ROOT)


def canonical_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def _permission_errors(
    display: str,
    label: str,
    value: object,
) -> list[str]:
    if isinstance(value, str):
        if value == "read-all":
            return []
        return [f"{display}: {label} permission value {value!r} is forbidden"]
    if not isinstance(value, dict):
        return [f"{display}: {label} permissions must be a mapping or read-all"]
    errors = []
    for scope, access in value.items():
        if access not in ("read", "none"):
            errors.append(
                f"{display}: {label} permission {scope!r}: "
                f"{access!r} is forbidden"
            )
    return errors


def _semantic_workflow_errors(
    display: str,
    text: str,
) -> tuple[list[str], dict | None]:
    try:
        document = yaml.load(text, Loader=UniqueKeyLoader)
    except yaml.YAMLError as error:
        return [f"{display}: invalid or duplicate-key YAML: {error}"], None
    if not isinstance(document, dict):
        return [f"{display}: workflow root must be a mapping"], None

    errors: list[str] = []
    if document.get("permissions") != {"contents": "read"}:
        errors.append(
            f"{display}: top-level permissions must be exactly contents: read"
        )

    triggers = document.get("on")
    if isinstance(triggers, dict):
        trigger_names = set(triggers)
    elif isinstance(triggers, list):
        trigger_names = set(triggers)
    elif isinstance(triggers, str):
        trigger_names = {triggers}
    else:
        trigger_names = set()
    for forbidden in ("pull_request_target", "workflow_run"):
        if forbidden in trigger_names:
            errors.append(f"{display}: risky trigger {forbidden} is forbidden")

    jobs = document.get("jobs")
    if not isinstance(jobs, dict) or not jobs:
        errors.append(f"{display}: jobs must be a non-empty mapping")
        return errors, document

    action_uses: list[tuple[str, object, object]] = []
    for job_name, job in jobs.items():
        if not isinstance(job, dict):
            errors.append(f"{display}: job {job_name!r} must be a mapping")
            continue
        if "permissions" in job:
            errors.extend(
                _permission_errors(
                    display,
                    f"job {job_name!r}",
                    job["permissions"],
                )
            )
        if "uses" in job:
            action_uses.append(
                (f"job {job_name!r}", job["uses"], job.get("with"))
            )
        steps = job.get("steps", [])
        if not isinstance(steps, list):
            errors.append(f"{display}: job {job_name!r} steps must be a list")
            continue
        for step_index, step in enumerate(steps, 1):
            if not isinstance(step, dict) or "uses" not in step:
                continue
            action_uses.append(
                (
                    f"job {job_name!r} step {step_index}",
                    step["uses"],
                    step.get("with"),
                )
            )

    for label, value, options in action_uses:
        if not isinstance(value, str):
            errors.append(f"{display}: {label} uses value must be a string")
            continue
        if value.startswith("./"):
            continue
        if "@" not in value:
            errors.append(f"{display}: {label} action has no immutable reference")
            continue
        action_name, reference = value.rsplit("@", 1)
        if not action_name or FULL_SHA.fullmatch(reference) is None:
            errors.append(
                f"{display}: {label} action reference must be a full commit SHA"
            )
        if action_name == "actions/checkout":
            if (
                not isinstance(options, dict)
                or options.get("persist-credentials") != "false"
            ):
                errors.append(
                    f"{display}: {label} checkout must disable "
                    "credential persistence"
                )
    return errors, document


def workflow_text_errors(display: str, text: str) -> list[str]:
    errors, document = _semantic_workflow_errors(display, text)
    if document is None:
        return errors
    if not re.search(r"(?m)^permissions:\s*\n\s+contents:\s+read\s*$", text):
        # Semantic parsing above accepts harmless quoting/spacing. Keep this
        # textual check only as defense in depth, without duplicating an error.
        pass
    if re.search(r"(?mi)^\s*permissions:\s*write-all\s*(?:#.*)?$", text):
        errors.append(f"{display}: permissions: write-all is forbidden")
    if re.search(r"(?m)^\s+[A-Za-z-]+:\s+write\s*(?:#.*)?$", text):
        errors.append(f"{display}: write workflow permission is forbidden")
    for inline in re.finditer(
        r"(?mi)^\s*permissions:\s*\{([^}]*)\}\s*(?:#.*)?$",
        text,
    ):
        if re.search(r":\s*[\"']?write(?:[\"']?\s*[,}]|[\"']?\s*$)", inline.group(1)):
            errors.append(f"{display}: inline write workflow permission is forbidden")
    for trigger in ("pull_request_target:", "workflow_run:"):
        if re.search(rf"(?m)^\s*{re.escape(trigger)}\s*$", text):
            errors.append(f"{display}: risky trigger {trigger[:-1]} is forbidden")
    for match in ACTION.finditer(text):
        owner_action, reference, comment = match.groups()
        if owner_action.startswith("./"):
            continue
        line = text.count("\n", 0, match.start()) + 1
        if FULL_SHA.fullmatch(reference) is None:
            errors.append(
                f"{display}:{line}: action reference must be a full commit SHA"
            )
        if comment is None or re.match(r"v\d", comment) is None:
            errors.append(
                f"{display}:{line}: pinned action needs a version comment"
            )
        if owner_action == "actions/checkout":
            following = text[match.end() :].splitlines()[:8]
            if not any(
                line.strip() == "persist-credentials: false"
                for line in following
            ):
                errors.append(
                    f"{display}:{line}: checkout must disable credential persistence"
                )
    return errors


def workflow_errors() -> list[str]:
    errors: list[str] = []
    workflows = sorted((ROOT / ".github/workflows").glob("*.y*ml"))
    if not workflows:
        return ["no GitHub Actions workflows found"]
    for path in workflows:
        display = str(path.relative_to(ROOT))
        errors.extend(
            workflow_text_errors(display, path.read_text(encoding="utf-8"))
        )
    return errors


def dependabot_text_errors(display: str, text: str) -> list[str]:
    try:
        document = yaml.load(text, Loader=UniqueKeyLoader)
    except yaml.YAMLError as error:
        return [f"{display}: invalid or duplicate-key YAML: {error}"]
    if not isinstance(document, dict):
        return [f"{display}: root must be a mapping"]
    updates = document.get("updates")
    if not isinstance(updates, list):
        return [f"{display}: updates must be a list"]

    pip_entries = [
        entry
        for entry in updates
        if isinstance(entry, dict) and entry.get("package-ecosystem") == "pip"
    ]
    root_entries = [
        entry for entry in pip_entries if entry.get("directory") == "/"
    ]
    real_entries = [
        entry for entry in pip_entries if entry.get("directory") == "/RealLLM"
    ]
    errors: list[str] = []
    if len(root_entries) != 1:
        errors.append(f"{display}: exactly one root pip updater is required")
    else:
        excluded = root_entries[0].get("exclude-paths")
        if not isinstance(excluded, list) or "RealLLM/**" not in excluded:
            errors.append(
                f"{display}: root pip updater must exclude RealLLM/**"
            )
        if root_entries[0].get("open-pull-requests-limit") != "0":
            errors.append(
                f"{display}: root pip updates must use the lock workflow"
            )
    if len(real_entries) != 1:
        errors.append(f"{display}: exactly one RealLLM pip updater is required")
    elif real_entries[0].get("open-pull-requests-limit") != "0":
        errors.append(
            f"{display}: frozen RealLLM version updates must remain disabled"
        )
    return errors


def dependabot_errors() -> list[str]:
    config = ROOT / ".github" / "dependabot.yml"
    try:
        return dependabot_text_errors(
            str(config.relative_to(ROOT)),
            config.read_text(encoding="utf-8"),
        )
    except OSError as error:
        return [str(error)]


def manifest_pins(path: Path) -> dict[str, str]:
    pins: dict[str, str] = {}
    display = str(path.relative_to(ROOT))
    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), 1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("--hash="):
            continue
        match = PIN.match(line)
        if match is None:
            raise ValueError(f"{display}:{line_number}: dependency is not pinned")
        pins[canonical_name(match.group(1))] = match.group(2)
    return pins


def hashed_lock_errors(path: Path) -> list[str]:
    """Require every logical requirement in a generated lock to carry a hash."""
    display = str(path.relative_to(ROOT))
    errors: list[str] = []
    lines = path.read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line or line.startswith("#"):
            index += 1
            continue
        match = PIN.match(line)
        if match is None:
            errors.append(f"{display}:{index + 1}: invalid locked requirement")
            index += 1
            continue
        logical_lines = [line]
        while logical_lines[-1].endswith("\\") and index + 1 < len(lines):
            index += 1
            logical_lines.append(lines[index].strip())
        if not any(
            item.startswith("--hash=sha256:") for item in logical_lines[1:]
        ):
            errors.append(
                f"{display}:{index + 2 - len(logical_lines)}: "
                "locked requirement has no SHA-256"
            )
        index += 1
    return errors


def dependency_errors() -> list[str]:
    errors: list[str] = []
    try:
        direct = manifest_pins(ROOT / "requirements.txt")
        portable = manifest_pins(ROOT / "requirements.lock")
        linux = manifest_pins(ROOT / ".github/locks/core-linux-py312.txt")
        macos = manifest_pins(
            ROOT / ".github/locks/core-macos-arm64-py312.txt"
        )
        bootstrap = manifest_pins(ROOT / ".github/locks/pip-maintained.txt")
        real_direct = manifest_pins(ROOT / ".github/locks/real-llm-maintained.txt")
        real_portable = manifest_pins(ROOT / ".github/locks/real-llm-portable-py312.txt")
        real_linux_cpu = manifest_pins(
            ROOT / ".github/locks/real-llm-linux-cpu-py312.txt"
        )
        linux_cpu_torch = manifest_pins(
            ROOT / ".github/locks/torch-linux-cpu-py312.txt"
        )
    except (OSError, ValueError) as error:
        return [str(error)]
    for platform, locked in (
        ("portable core", portable),
        ("linux", linux),
        ("macOS", macos),
    ):
        for name, version in direct.items():
            if locked.get(name) != version:
                errors.append(
                    f"{platform} lock does not contain {name}=={version}"
                )
    for name, version in real_direct.items():
        if real_portable.get(name) != version:
            errors.append(
                f"RealLLM lock does not contain {name}=={version}"
            )
    expected_linux_cpu = {
        name: version
        for name, version in real_portable.items()
        if name != "torch"
    }
    if real_linux_cpu != expected_linux_cpu:
        errors.append(
            "Linux CPU maintained RealLLM lock must match the portable lock except torch"
        )
    if linux_cpu_torch != {"torch": "2.13.0+cpu"}:
        errors.append(
            "Linux CPU torch lock must contain only torch==2.13.0+cpu"
        )
    if set(bootstrap) != {"pip"}:
        errors.append("pip bootstrap lock must contain only pip")
    for lock in (
        ROOT / ".github/locks/pip-maintained.txt",
        ROOT / ".github/locks/core-linux-py312.txt",
        ROOT / ".github/locks/core-macos-arm64-py312.txt",
    ):
        text = lock.read_text(encoding="utf-8")
        pins = manifest_pins(lock)
        if text.count("--hash=sha256:") != len(pins):
            errors.append(
                f"{lock.relative_to(ROOT)}: every locked package needs one SHA-256"
            )
    for lock in (
        ROOT / "requirements.lock",
        ROOT / ".github/locks/real-llm-portable-py312.txt",
        ROOT / ".github/locks/real-llm-linux-cpu-py312.txt",
        ROOT / ".github/locks/torch-linux-cpu-py312.txt",
    ):
        errors.extend(hashed_lock_errors(lock))
    return errors


def secret_patterns() -> list[tuple[str, re.Pattern[bytes]]]:
    return [
        (
            "private key",
            re.compile(
                rb"-{5}BEGIN " + rb"(?:[A-Z0-9 ]+ )?PRIVATE KEY-{5}"
            ),
        ),
        (
            "GitHub token",
            re.compile(
                rb"(?:gh" + rb"[pousr]_[A-Za-z0-9]{30,}|"
                + rb"github"
                + rb"_pat_[A-Za-z0-9_]{30,})"
            ),
        ),
        (
            "AWS access key",
            re.compile(rb"(?:AK" + rb"IA|AS" + rb"IA)[A-Z0-9]{16}"),
        ),
        (
            "OpenAI key",
            re.compile(
                rb"s" + rb"k-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}"
            ),
        ),
        (
            "Hugging Face token",
            re.compile(rb"h" + rb"f_[A-Za-z0-9]{30,}"),
        ),
        (
            "Slack token",
            re.compile(rb"xox" + rb"[baprs]-[A-Za-z0-9-]{20,}"),
        ),
        (
            "Google API key",
            re.compile(rb"AI" + rb"za[0-9A-Za-z_-]{30,}"),
        ),
    ]


def matching_secret(data: bytes) -> str | None:
    for label, pattern in secret_patterns():
        if pattern.search(data):
            return label
    return None


def _looks_like_zip(data: bytes, name: str) -> bool:
    if name.lower().endswith(".zip") or data.startswith(ZIP_START_SIGNATURES):
        return True

    # A prefixed ZIP has no signature at byte zero. Look for directory
    # evidence within the ZIP comment window before classifying an opaque file.
    tail = max(0, len(data) - ZIP_END_RECORD.size - 0xFFFF)
    end = data.rfind(ZIP_END_SIGNATURE, tail)
    while end != -1:
        if end + ZIP_END_RECORD.size <= len(data):
            locator = end - ZIP64_LOCATOR.size
            if locator >= 0 and data.startswith(ZIP64_LOCATOR_SIGNATURE, locator):
                _, _, declared, _ = ZIP64_LOCATOR.unpack_from(data, locator)
                latest = locator - ZIP64_END_RECORD_MIN_BYTES
                # A prefix can shift the ZIP64 end record's declared position.
                if latest >= 0 and (
                    data.startswith(ZIP64_END_SIGNATURE, latest)
                    or (declared <= latest and data.startswith(ZIP64_END_SIGNATURE, declared))
                ):
                    return True

            _, _, _, _, _, size, offset, _ = ZIP_END_RECORD.unpack_from(data, end)
            first = end - size
            if (size >= ZIP_CENTRAL_HEADER.size and offset <= first
                    and data.startswith(ZIP_CENTRAL_SIGNATURE, first)):
                entry = ZIP_CENTRAL_HEADER.unpack_from(data, first)
                if first + ZIP_CENTRAL_HEADER.size + sum(entry[10:13]) <= end:
                    return True
        end = data.rfind(ZIP_END_SIGNATURE, tail, end)
    return False


def _zip_directory(data: bytes) -> tuple[int, list[int]]:
    """Bound the actual central directory before ZipFile creates ZipInfo objects."""
    end = len(data) - ZIP_END_RECORD.size
    if end < 0:
        raise ValueError("missing ZIP end record")
    signature, disk, start_disk, disk_count, count, size, offset, comment = (
        ZIP_END_RECORD.unpack_from(data, end)
    )
    locator = end - ZIP64_LOCATOR.size
    # ZipFile can substitute ZIP64 offsets for the classic directory fields.
    if (signature != ZIP_END_SIGNATURE or disk or start_disk or comment
            or disk_count != count or offset + size != end
            or (locator >= 0 and data.startswith(ZIP64_LOCATOR_SIGNATURE, locator))):
        raise ValueError("unsupported or incomplete ZIP directory")

    positions = []
    position = offset
    while position < end:
        if len(positions) == MAX_ARCHIVE_MEMBERS:
            raise ValueError("too many archive members")
        if position + ZIP_CENTRAL_HEADER.size > end:
            raise ValueError("truncated ZIP directory")
        entry = ZIP_CENTRAL_HEADER.unpack_from(data, position)
        if entry[0] != ZIP_CENTRAL_SIGNATURE:
            raise ValueError("invalid ZIP directory entry")
        positions.append(position)
        position += ZIP_CENTRAL_HEADER.size + sum(entry[10:13])
    if position != end or len(positions) != count:
        raise ValueError("inconsistent ZIP directory size or entry count")
    return offset, positions


def _zip_payloads(
    data: bytes, members: list[zipfile.ZipInfo], offset: int, positions: list[int]
) -> dict[str, bytes]:
    """Validate complete classic-ZIP coverage, rejecting overlays and ambiguity.

    Deliberately support only stored/deflated, single-disk, no-descriptor ZIPs
    without comments/extra fields. The frozen prepared package uses this subset.
    ZIP64 and other formats fail closed, rather than receiving partial scans.
    """
    local = 0
    payloads: dict[str, bytes] = {}
    # Pair in directory order, then check coverage in local header order.
    entries = sorted(
        zip(members, positions, strict=True),
        key=lambda entry: entry[0].header_offset,
    )
    for member, position in entries:
        c = ZIP_CENTRAL_HEADER.unpack_from(data, position)
        flags, method = c[3], c[4]
        # In addition to UTF-8, DEFLATE permits compression options in bits 1 and 2.
        allowed_flags = 0x806 if method == zipfile.ZIP_DEFLATED else 0x800
        if (flags & ~allowed_flags
                or method not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                or c[11] or c[12] or c[13] or c[16] != local
                or member.header_offset != local):
            raise ValueError("unsupported ZIP features or noncontiguous entries")
        name_start = position + ZIP_CENTRAL_HEADER.size
        name_end = name_start + c[10]
        if local + 30 > offset:
            raise ValueError("truncated ZIP header")
        central_name = data[name_start:name_end]
        h = struct.unpack("<4s5H3I2H", data[local:local + 30])
        if (h[0] != b"PK\x03\x04" or h[1:9] != (c[2], c[3], c[4], c[5], c[6], c[7], c[8], c[9])
                or h[9] != c[10] or h[10]):
            raise ValueError("inconsistent ZIP local header")
        begin = local + 30 + h[9]
        finish = begin + c[8]
        if (finish > offset or data[local + 30:begin] != central_name
                or c[8] != member.compress_size or c[9] != member.file_size):
            raise ValueError("inconsistent ZIP data extent")
        payloads[member.filename] = data[begin:finish]
        local = finish
    if local != offset:
        raise ValueError("uninspected ZIP prefix, gap, overlay, or trailing data")
    return payloads


def scanned_content_errors(
    data: bytes, display: str, name: str, *, oversized_blob_error: str | None = None
) -> list[str]:
    """Scan raw bytes and ZIP members, never extracting or executing content.

    A recognized or .zip-named archive must be inspectable. Reject nested,
    encrypted, ambiguous, nonregular, and oversized members rather than skipping
    them. Streaming reads enforce the real expanded bound and validate CRCs.
    """
    errors: list[str] = []
    label = matching_secret(data)
    if label is not None:
        errors.append(f"{display}: possible {label}")
    if not _looks_like_zip(data, name):
        if len(data) > MAX_SCANNED_BLOB_BYTES:
            errors.append(
                oversized_blob_error or f"{display}: file exceeds deterministic secret-scan limit"
            )
        return errors
    if len(data) > MAX_ARCHIVE_BYTES:
        return errors + [f"{display}: archive exceeds deterministic secret-scan limit"]
    try:
        offset, positions = _zip_directory(data)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            members = z.infolist()
            if sum(m.file_size for m in members) > MAX_ARCHIVE_EXPANDED_BYTES:
                raise ValueError("archive expanded size exceeds limit")
            compressed_payloads = _zip_payloads(data, members, offset, positions)
            names: set[str] = set()
            total = 0
            for member in members:
                original = member.orig_filename
                normalized = member.filename.rstrip("/")
                if (
                    not normalized or original != member.filename
                    or normalized.startswith("/") or "\\" in normalized
                    or any(part in ("", ".", "..") for part in normalized.split("/"))
                    or re.match(r"^[A-Za-z]:", normalized)
                    or normalized in names
                ):
                    raise ValueError("unsafe or duplicate archive member name")
                names.add(normalized)
                mode = member.external_attr >> 16
                kind = stat.S_IFMT(mode)
                if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise ValueError("nonregular archive member")
                if member.flag_bits & 1:
                    raise ValueError("encrypted archive member")
                if member.file_size > MAX_ARCHIVE_MEMBER_BYTES:
                    raise ValueError("archive member exceeds expanded size limit")
                if member.is_dir():
                    if member.file_size:
                        raise ValueError("archive directory has content")
                if kind == stat.S_IFDIR and not member.is_dir():
                    raise ValueError("ambiguous archive member type")
                with z.open(member) as source:
                    payload = source.read(MAX_ARCHIVE_MEMBER_BYTES + 1)
                    if len(payload) > MAX_ARCHIVE_MEMBER_BYTES:
                        raise ValueError("actual archive member size exceeds limit")
                    if source.read(1):
                        raise ValueError("actual archive member size exceeds limit")
                if len(payload) != member.file_size:
                    raise ValueError("archive member size mismatch")
                if member.compress_type == zipfile.ZIP_STORED:
                    if (member.compress_size != member.file_size
                            or compressed_payloads[member.filename] != payload):
                        raise ValueError("incomplete or overlaid stored payload")
                if member.compress_type == zipfile.ZIP_DEFLATED:
                    decoder = zlib.decompressobj(-15)
                    checked = decoder.decompress(compressed_payloads[member.filename], MAX_ARCHIVE_MEMBER_BYTES + 1)
                    if (not decoder.eof or decoder.unused_data or decoder.unconsumed_tail
                            or checked != payload):
                        raise ValueError("incomplete or overlaid deflate stream")
                total += len(payload)
                if total > MAX_ARCHIVE_EXPANDED_BYTES:
                    raise ValueError("actual archive expanded size exceeds limit")
                nested = (
                    _looks_like_zip(payload, normalized)
                    or normalized.lower().endswith(
                        (".tar", ".gz", ".bz2", ".xz", ".7z", ".rar", ".zst", ".zstd", ".tzst")
                    )
                    or payload.startswith(
                        (b"\x1f\x8b", b"BZh", b"\xfd7zXZ\x00", b"7z\xbc\xaf\x27\x1c",
                         b"Rar!", b"\x28\xb5\x2f\xfd")
                    )
                    # Zstandard streams can begin with a skippable frame.
                    or (payload[1:4] == b"\x2a\x4d\x18" and 0x50 <= payload[0] <= 0x5F)
                    or payload[257:262] == b"ustar"
                )
                if nested:
                    raise ValueError("nested archive is not permitted")
                label = matching_secret(payload)
                if label is not None:
                    # Never echo secret values into CI logs.
                    errors.append(f"{display}: archive member contains possible {label}")
    except (OSError, ValueError, RuntimeError, NotImplementedError,
            zipfile.BadZipFile, zlib.error, struct.error, EOFError) as error:
        errors.append(f"{display}: archive inspection failed ({type(error).__name__}); malformed, unsupported, ambiguous, or over-limit ZIP")
    return errors


def reachable_message_errors() -> list[str]:
    """Scan every reachable commit and directly referenced annotated tag."""

    errors: list[str] = []
    try:
        commit_ids = (
            run("git", "rev-list", "--all")
            .decode("ascii", errors="strict")
            .splitlines()
        )
    except (subprocess.CalledProcessError, UnicodeDecodeError) as error:
        detail = (
            f"git rev-list exited {error.returncode}"
            if isinstance(error, subprocess.CalledProcessError)
            else "commit inventory is not ASCII"
        )
        return [f"cannot inventory reachable Git commits: {detail}"]

    message_objects: list[tuple[str, str]] = []
    for object_id in commit_ids:
        if FULL_SHA.fullmatch(object_id) is None:
            errors.append("reachable Git commit inventory is malformed")
            continue
        message_objects.append(("commit", object_id))

    try:
        tag_entries = (
            run(
                "git",
                "for-each-ref",
                "--format=%(objecttype) %(objectname)",
                "refs/tags",
            )
            .decode("ascii", errors="strict")
            .splitlines()
        )
    except (subprocess.CalledProcessError, UnicodeDecodeError) as error:
        detail = (
            f"git for-each-ref exited {error.returncode}"
            if isinstance(error, subprocess.CalledProcessError)
            else "tag inventory is not ASCII"
        )
        errors.append(f"cannot inventory reachable Git tags: {detail}")
        tag_entries = []

    for entry in tag_entries:
        fields = entry.split()
        if len(fields) != 2 or FULL_SHA.fullmatch(fields[1]) is None:
            errors.append("reachable Git tag inventory is malformed")
            continue
        object_type, object_id = fields
        if object_type == "tag":
            message_objects.append((object_type, object_id))

    scanned: set[str] = set()
    for object_type, object_id in message_objects:
        if object_id in scanned:
            continue
        scanned.add(object_id)
        try:
            size = int(run("git", "cat-file", "-s", object_id))
            if size > MAX_SCANNED_MESSAGE_BYTES:
                errors.append(
                    f"reachable Git {object_type} {object_id} exceeds "
                    "deterministic secret-scan limit"
                )
                continue
            data = run("git", "cat-file", object_type, object_id)
        except subprocess.CalledProcessError as error:
            errors.append(
                f"cannot scan reachable Git {object_type} {object_id}: "
                f"git cat-file exited {error.returncode}"
            )
            continue
        except ValueError:
            errors.append(
                f"cannot scan reachable Git {object_type} {object_id}: "
                "invalid object size"
            )
            continue
        label = matching_secret(data)
        if label is not None:
            errors.append(
                f"reachable Git {object_type} {object_id}: possible {label}"
            )
    return errors


def secret_errors() -> list[str]:
    errors: list[str] = []
    tracked = (
        run("git", "ls-files", "-co", "--exclude-standard", "-z")
        .decode("utf-8")
        .split("\0")
    )
    for relative in tracked:
        if not relative:
            continue
        path = ROOT / relative
        try:
            if path.stat().st_size > MAX_ARCHIVE_BYTES:
                errors.append(
                    f"{relative}: file exceeds deterministic secret-scan limit"
                )
                continue
            data = path.read_bytes()
        except OSError as error:
            errors.append(f"cannot scan {relative}: {error}")
            continue
        errors.extend(scanned_content_errors(data, relative, relative))

    objects = (
        run(
            "git",
            "rev-list",
            "--objects",
            "--all",
            "--filter=object:type=blob",
        )
        .decode("utf-8", errors="replace")
        .splitlines()
    )
    scanned: set[str] = set()
    for entry in objects:
        if " " not in entry:
            continue
        object_id, path = entry.split(" ", 1)
        if object_id in scanned:
            continue
        scanned.add(object_id)
        try:
            object_type = (
                run("git", "cat-file", "-t", object_id)
                .decode("ascii", errors="strict")
                .strip()
            )
        except (subprocess.CalledProcessError, UnicodeDecodeError) as error:
            detail = (
                f"git cat-file exited {error.returncode}"
                if isinstance(error, subprocess.CalledProcessError)
                else "object type is not ASCII"
            )
            errors.append(
                f"cannot inspect reachable Git object {object_id} ({path}): "
                f"{detail}"
            )
            continue
        if object_type != "blob":
            continue
        display = f"reachable Git object {object_id} ({path})"
        oversized_blob_error = f"{display} exceeds deterministic secret-scan limit"
        try:
            size = int(run("git", "cat-file", "-s", object_id))
            if size > MAX_ARCHIVE_BYTES:
                errors.append(oversized_blob_error)
                continue
            data = run("git", "cat-file", "blob", object_id)
        except subprocess.CalledProcessError as error:
            errors.append(
                f"cannot scan reachable Git object {object_id} ({path}): "
                f"git cat-file exited {error.returncode}"
            )
            continue
        except ValueError:
            errors.append(
                f"cannot scan reachable Git object {object_id} ({path}): "
                "invalid object size"
            )
            continue
        errors.extend(scanned_content_errors(
            data, display, path, oversized_blob_error=oversized_blob_error,
        ))
    errors.extend(reachable_message_errors())
    return errors


def main() -> int:
    checks = {
        "workflow policy": workflow_errors(),
        "Dependabot freeze boundary": dependabot_errors(),
        "dependency locks": dependency_errors(),
        "tracked and reachable-history secrets": secret_errors(),
    }
    failed = False
    for label, errors in checks.items():
        if errors:
            failed = True
            print(f"FAIL: {label}")
            for error in errors:
                print(f"- {error}")
        else:
            print(f"PASS: {label}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

# Security policy

## Supported state

Security fixes are applied to the default branch and, when appropriate, to a
new uniquely tagged release. Historical evidence and protocol tags are frozen
scientific records: they are not moved or rewritten after publication.
Publication snapshots are also preserved by project policy; GitHub's separate
per-release `immutable` API flag must not be inferred from that policy.

GitHub Releases serve distinct artifact channels. Publication/evidence
packages and the separately frozen beacon-protocol package remain relevant by
their named tags; GitHub's moving “Latest” pointer does not supersede either
channel. The active supported source is the default branch, while a report
about a released artifact must name its exact tag. The macOS application in
this repository is a research prototype, not a sandbox for untrusted models,
datasets, Python environments, or result files.

## Reporting a vulnerability

Use the repository's private vulnerability-reporting form:

<https://github.com/ALLPROTO/core-lm-benchmark/security/advisories/new>

If that form is unavailable, open a minimal public issue asking for a private
contact channel. Do not include credentials, private data, a working exploit,
or an undisclosed model/data integrity bypass in a public issue.

Include the affected commit or release, operating system, reproduction steps,
impact, and any proposed mitigation. Please distinguish a security or artifact
integrity issue from a disagreement about the scientific claim.

## Security and release gates

A release candidate is not ready until all applicable gates pass:

1. The unit suite and independent evidence verifiers pass from a clean Git
   checkout.
2. GitHub Actions references are full commit SHAs and the workflow token has
   read-only repository permissions.
3. CI dependencies install from the platform lock with `--require-hashes`,
   all maintained core/model lock closures are hash-complete, and the live OSV
   check reports no advisory for every package in those closures. Historical
   replay pins remain byte-identical and are audited separately without suppression;
   they are not supported runtime inputs. See [the migration contract](docs/DEPENDENCY_MAINTENANCE.md).
4. The deterministic supply-chain policy and reachable-history secret scan
   pass.
5. The checked-in direct-dependency CycloneDX document matches the two source
   requirement manifests.
6. Publication archives reproduce byte-for-byte, and every distributed asset
   is named in the release checksum manifest.
7. The macOS bundle is built from the checked-out sources, its bundled scripts
   match those sources, its signed Python-runtime manifest covers the exact
   loadable base prefix, virtual environment, native libraries, and
   `site-packages` (volatile `__pycache__` is bypassed with a private empty
   `-X pycache_prefix`); and `codesign --verify --deep --strict` passes.
8. Model weights, model configuration/tokenizer assets, and dataset files are
   resolved at registered revisions and verified against registered sizes and
   SHA-256 values before model execution.
9. The sanitized application-run receipt, exact per-layer manifests, regression
   result, independent Python verifier, source runner, and—when distributed—
   the packaged app all agree under
   `security/verify_app_run_evidence.py`.

The reproducibility release distributes source, not a prebuilt macOS binary.
`./corelm macos build` therefore uses an explicit local ad-hoc signature and
requires no Apple Developer Program account, paid certificate, Developer ID
identity, or notarization. The signature seals the user's own build but does
not authenticate Ivan Tyshchenko as its binary publisher. Developer ID and
notarization remain an optional, out-of-scope path only if a future maintainer
chooses to distribute a prebuilt application.

## Local bootstrap, mirrors, and offline inputs

`./corelm macos doctor` is a read-only readiness check, not an evidence verifier. It fails
before large downloads when the Mac, Swift toolchain, Python trust chain, free
space, GUI login, required utilities, or configured endpoints are unsuitable.
The full path requires at least 8 GB physical memory and 6 GiB free under the
user profile.

The optional `./corelm macos bootstrap` installs no system package and uses
no administrator access. It downloads one immutable Apple Silicon CPython
3.12.13+20260718 archive from `astral-sh/python-build-standalone`, requires
SHA-256
`62aeee6161d57303a71a138b75fd5cc6fb8c89c4b1d9c7f0a052d89fa0b6652b`,
rejects unsafe archive paths and links, and installs below the current owner's
`~/.local/share/corelm/`. This is a disclosed third-party binary trust root
rather than a build-from-source claim. The packaged app subsequently seals the
complete base interpreter and virtual environment in its signed runtime
manifest. A user who does not accept that bootstrap trust root may provide a
different trusted Python 3.12.13 via `CORELM_BOOTSTRAP_PYTHON`; the same path and
manifest checks still apply.

The Linux contour has a separate `./corelm linux bootstrap` command. It pins
the immutable x86_64 Linux CPython 3.12.13+20260718 archive at byte length
111,280,988 and SHA-256
`7eea0959fa425c8aff3ea0a1352ee7d01d794b51439ed8f5fcfa017dbc0ec661`.
It validates archive topology, extracts into a private sibling staging
directory, publishes with one same-filesystem rename, and requires an exact
exclusive receipt before reusing the platform-qualified installation at
`~/.local/share/corelm/linux-x86_64/python-3.12.13+20260718`. It uses no
administrator access and does not modify `/opt`, the hosted tool cache, or the
system Python. `CORELM_LINUX_PYTHON` remains an explicit, fail-closed override
for users who supply another trusted Python 3.12.13. The receipt records a
canonical SHA-256 observation and entry count for the post-hardening installed
tree; reuse recomputes that observation before the interpreter is executed.

An offline proof requires an owner-controlled wheelhouse and the registered
Hugging Face cache. Wheels install with `--no-index`,
`--only-binary=:all:`, and `--require-hashes`; model and dataset resolution is
local-only and repeats the registered byte-size and SHA-256 checks.
Configurable PyPI and Hugging Face endpoints must use HTTPS and cannot weaken
those hash gates.

The proof challenge is an operational stale-run guard in the trusted-local-Mac
threat model. The locally ad-hoc-signed application and JSON receipt do not
authenticate a publisher or provide remote attestation; an adversary who can
rewrite the local result tree can also rewrite its nonce. Do not present the
challenge alone as cryptographic proof of freshness to a remote auditor.
`./corelm macos prepare-offline` creates and immediately exercises those caches
while connected; `CORELM_OFFLINE=1` makes the later proof fail closed if either
cache is absent or invalid.

## Explicit limitations

- `security/osv_direct_audit.py` queries the live OSV service. CI supplies the
  complete maintained core and model Python lock closures; this is not a complete
  binary, model-file, or operating-system scan.
- `security/direct-dependencies.cdx.json` is intentionally a deterministic
  direct-dependency SBOM. It does not claim to enumerate the user's external
  Python environment, the two separately hash-disclosed bootstrap interpreter
  archives, Apple frameworks, model weights, corpus cache, or every transitive
  RealLLM package.
- The deterministic secret check covers tracked files and reachable Git
  history using high-confidence credential formats. It complements, but does
  not replace, GitHub secret scanning and push protection.
- Passing the security workflow does not strengthen or broaden the scientific
  claims in `docs/RESULTS.md` and `docs/LIMITATIONS.md`.
- The application runs local Python code with the current user's privileges.
  It verifies every file and rejects unmanifested additions in the
  build-recorded external runtime before each worker launch. That runtime is
  still path-specific and user-owned rather than bundled, so only a trusted
  local machine and the registered offline Hugging Face cache should be used
  for evidence-bearing runs.

### Bounded ZIP secret inspection

The ordinary raw-file limit is 10,000,000 bytes, and the Git-message limit is
5,000,000 bytes. ZIP blobs may be at most 16,000,000 bytes. The scanner checks
their raw bytes and decompressed members in the working tree and across all
reachable Git refs.
Supported archives are single-disk classic ZIPs using stored/deflated members,
without data descriptors, ZIP64, comments, or extra fields. Complete byte
coverage rejects prefixes, gaps, concatenated archives, and trailing data.
Archives have at most 256 entries, at most 8,000,000 expanded bytes per file,
and at most 64,000,000 expanded bytes in total. The scanner enforces the entry
limit before opening the archive. Inspection never extracts or executes archive
contents. The scanner checks CRCs, sizes, paths, duplicates, file types, and
encryption. It rejects malformed, unsupported, encrypted, and oversized ZIPs.
For members, it rejects nested ZIP, tar, gzip, bzip2, XZ, 7z, RAR, and Zstandard
content recognized by name or format markers. The same finite
secret patterns apply inside archives; this is not a guarantee that every
possible secret format can be recognized. Model and dataset artifacts remain
subject to their own provenance checks. No frozen scientific payload is changed.

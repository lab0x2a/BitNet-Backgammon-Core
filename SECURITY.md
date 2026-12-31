# Core release checks

Core uses GitHub-hosted runners. Changes to main and pull requests run compatibility tests, CodeQL security-extended for Python and Actions, and a PyPI advisory check of the hash-pinned build set and the Linux Python 3.11 trainer resolution. CI rejects missing scans, CodeQL errors, security findings at 7.0 and above, and non-withdrawn advisories in that resolution. Other platforms can resolve different dependencies. Dependabot monitors pip and workflow updates.

## Signing

Dispatch Core compatibility manually on main at the reviewed commit. The signing job runs only after every platform and scan succeeds. It has no repository contents write access. It downloads the tested Linux artifacts, checks their manifest and signs the four payloads and SHA256SUMS.txt using keyless Cosign with GitHub Actions OIDC. Each file has a detached Sigstore bundle. The separate GitHub build provenance attestation binds the five subjects to their workflow and source revision. Checksums alone provide no signer identity. These signatures authenticate the workflow, not a personal signing key or Windows executable.

Release maintainers must use the core-signed artifact from that run without rebuilding. Verify the source commit against the tag and the bundles before publishing. Do not substitute unsigned local output. Preserve all repository approval requirements.

## Verify downloads

Download all release assets to an empty directory. Using Bash, GitHub CLI and Cosign 3, set COMMIT to the trusted full commit ID for the release. The workflow identity uses main because the release tag is created after signing.

```bash
set -euo pipefail
repo=lab0x2a/BitNet-Backgammon-Core
workflow="$repo/.github/workflows/tests.yml"
for file in bitnet_backgammon_core.py bitnet_backgammon_trainer.py *.whl *.tar.gz SHA256SUMS.txt; do
  cosign verify-blob --bundle "$file.sigstore.json" \
    --certificate-identity "https://github.com/$workflow@refs/heads/main" \
    --certificate-oidc-issuer https://token.actions.githubusercontent.com "$file"
  gh attestation verify "$file" -R "$repo" --bundle provenance.jsonl \
    --signer-workflow "$workflow" --source-ref refs/heads/main \
    --source-digest "${COMMIT:?set the full release commit}" --deny-self-hosted-runners
done
sha256sum --check SHA256SUMS.txt
```

Verify before importing a module, installing a package or running training tools. Model files and external converters are outside the signed Core distribution.

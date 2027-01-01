# Core release checks

Core uses GitHub-hosted runners. Changes to main and pull requests run compatibility tests, CodeQL security-extended for Python and Actions, and a PyPI advisory check of the hash-pinned build set and the Linux Python 3.11 trainer resolution. CI rejects missing scans, CodeQL errors, security findings at 7.0 and above, and non-withdrawn advisories in that resolution. Other platforms can resolve different dependencies. Dependabot monitors pip and workflow updates.

## Signing

Dispatch Core compatibility manually on main at the reviewed commit. The signing job runs only after every platform and scan succeeds. It has no repository contents write access. It downloads the tested Linux artifacts, checks their manifest and signs the four payloads and SHA256SUMS.txt using keyless Cosign with GitHub Actions OIDC. Each file has a detached Sigstore bundle. The separate GitHub build provenance attestation binds the five subjects to their workflow and source revision. Checksums alone provide no signer identity. These signatures authenticate the workflow, not a personal signing key or Windows executable.

Release maintainers must use the core-signed artifact from that run without rebuilding. Verify the source commit against the tag and the bundles before publishing. Do not substitute unsigned local output. Preserve all repository approval requirements.

## Verify Core before downstream packaging

Use a trusted checkout of this repository containing [the verifier](tools/verify_release.py). Run these commands from its root with Python 3.11+, Git, authenticated GitHub CLI and Cosign 3 on PATH. Use a fresh directory outside your application and keep it off PATH. The commands work in Bash and PowerShell. Stop on any nonzero exit.

```sh
gh release download v0.2.3 -R lab0x2a/BitNet-Backgammon-Core --dir core-verify
python -I -S tools/verify_release.py core-verify 0.2.3 13ad8c963da04579c42489ece61fa72a4e93dfd93e39ff84ac9054e75b78a78f
```

The verifier checks the official lightweight tag against the independently pinned commit. It verifies each of the five detached signatures with Cosign and each subject in the shared GitHub SLSA provenance bundle. The expected issuer is `https://token.actions.githubusercontent.com`. The exact identity is `https://github.com/lab0x2a/BitNet-Backgammon-Core/.github/workflows/tests.yml@refs/heads/main` because the workflow signs on main before tagging. Both checks bind to the supplied commit. The verifier also recalculates and compares all four payload hashes with the signed manifest. GitHub-generated source snapshots are outside this set.

For [v0.2.3](https://github.com/lab0x2a/BitNet-Backgammon-Core/releases/tag/v0.2.3), record these values in the downstream dependency pin and build evidence.

| Field | Verified value |
| --- | --- |
| Core source commit | `13ad8c963da04579c42489ece61fa72a4e93dfd93e39ff84ac9054e75b78a78f` |
| bitnet_backgammon_core.py SHA-256 | `c9b7a946325b25d1442e3de3dea726b2e74bf487ff0eb9d32560bf24d3a1f444` |
| Signing workflow | [Run 53033040567](https://github.com/lab0x2a/BitNet-Backgammon-Core/actions/runs/53033040567) |

Only after success, copy the verified standalone Core file byte for byte into the application staging directory. Recompute its SHA-256 there immediately before packaging and abort on mismatch. Prevent line-ending conversion. Keep the verification output with the build record. For upgrades review a new tag, commit and digest together.

To test rejection, make a disposable copy of the download directory, append one byte to its Core module and rerun the verifier against that copy. Expect a nonzero exit. Never import or package the modified file.

## Windows signing boundary

Core distributes Python source and a platform-independent wheel. These artifacts use Sigstore and need no Azure certificate profile or account. Downstream Windows maintainers verify the Core input first, then use their own approved Azure Public Trust Authenticode process for Windows-native outputs and verify the signature and timestamp on the final executable. Signing the executable does not verify the origin of its inputs. Core signatures do not sign the executable. If Core starts distributing native Windows files such as DLLs or executables, assess Azure signing, publisher identity, timestamping and verification for those binaries before release. Model files and external converters are outside Core's signed distribution.

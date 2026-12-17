# PM-002: Trivy gate blocked the first release (42 findings)

- **Date:** 2026-12-14
- **Component:** CI pipeline, container images
- **Severity:** Low (the gate did its job)
- **Status:** Resolved

## Summary
The first CI run on `main` (run 49266137772, commit `4ef4bbf`) failed in both "Build, scan and publish" jobs. Gitleaks, all unit tests, Terraform validation, Helm lint and the report-only misconfiguration scan passed. Trivy found fixable HIGH or CRITICAL issues in both images, so nothing was pushed to GHCR.

## Findings (42 in total)
| Image | Layer | Count | What |
|---|---|---|---|
| payments-svc | Alpine OS | 2 | `musl` 1.2.5-r3 |
| payments-svc | Go binary | 28 (1 CRITICAL, 27 HIGH) | Go `stdlib` v1.23.12 (26 CVEs) and `klauspost/compress` v1.17.9 (2 CVEs) |
| orders-api | Debian OS | 9 HIGH | glibc, openssl, zstd |
| orders-api | Python | 3 HIGH | `starlette` 0.41.3 |

A Go binary carries the standard library of the compiler that built it, so 26 of the findings disappeared by changing the builder image, not the code.

## Root cause
Base images, the Go toolchain and Python dependencies had been pinned a few hours earlier and were already behind fixed releases.

## Fix (commit `353ff9a`)
- `golang:1.23` to `1.27`, `alpine:3.20` to `3.25`, plus `apk upgrade` and `apt-get upgrade` in the runtime stages
- `klauspost/compress` to v1.20.2
- FastAPI 0.168.0 with Starlette 1.10.0

The FastAPI upgrade did not install: it needs `opentelemetry-api>=1.44.0` while the SDK was pinned to 1.29.0, and pip reported `ResolutionImpossible`. The fix was to upgrade the whole FastAPI, Starlette and OpenTelemetry family together, resolved on Python 3.12 (the container runtime) rather than on the laptop's Python 3.14. A new test now imports and instruments with the OpenTelemetry packages, because the application swallows `ImportError` and would otherwise lose tracing silently.

After the fix the local Trivy run showed 0 findings for both images and CI was green.

## A second mistake inside the first
My local scan helper ended with `grep ... || echo "clean"`. When the orders-api image failed to build, Trivy crashed, grep found nothing, and the script printed "clean". A false negative from a security check. The helper now verifies the image exists and trusts Trivy's exit code (`scripts/verify-image.sh`).

## Side effects
Dependabot opened roughly ten to fifteen pull requests within minutes of being enabled. They were closed and the configuration now groups minor and patch updates and limits open PRs.

## Action items
| Item | Status |
|---|---|
| Trivy gate stays blocking on fixable HIGH/CRITICAL | Kept |
| Local verification script with correct exit handling | Done |
| Dependabot grouping and PR limits | Done |
| Pin base images by digest | Open |

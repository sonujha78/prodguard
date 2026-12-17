# PM-008: A kubeconfig reached the public repository; sealed secrets were silently ignored

- **Date:** 2026-12-14
- **Component:** Git repository
- **Severity:** Medium (secret hygiene, no known exposure)
- **Status:** Resolved

## Part 1: kubeconfig committed
The Terraform kind provider writes a kubeconfig next to the configuration (`infra/terraform/prodguard-config`). `git add -A` picked it up and commit `34422fd` pushed it to the public repository.

- **Detected** by reading `git status --short` before committing the next change, within the same session.
- **Impact:** low. The cluster listens on `127.0.0.1` only, and the key pair is destroyed with the cluster.
- **Fix:** `git rm --cached`, a `.gitignore` rule (`infra/terraform/*-config`), commit amended and force-pushed. Gitleaks now runs on every push with full history.

## Part 2: sealed secrets were not committed
The first `.gitignore` contained `secrets/`, which also matched `platform/secrets/`. After "committing the sealed secrets", `git status` showed only a Makefile change: the two `*.sealed.yaml` files had never been staged. Commit `fc6e177` added them with a rule that allows only `*.sealed.yaml` in that folder and still blocks anything else.

## Lessons
- "Commit succeeded" does not mean "everything I expected was committed". Read `git status` before every push.
- Generated files (kubeconfig, state) belong in `.gitignore` from the first commit.
- Encrypt first, then commit: SealedSecrets are safe in a public repository, plain Secrets never are.

## Action items
| Item | Status |
|---|---|
| Gitleaks in CI with full history | Done |
| `.gitignore` rule limiting `platform/secrets` to `*.sealed.yaml` | Done |

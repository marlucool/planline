# Planline GitHub Actions automation

This page describes the repository automation and the controls around it.

## Continuous integration

Pull requests targeting `main` and pushes run the Python test matrix on CPython 3.11, 3.12 and 3.13, the browser UI suite, frontend syntax checks and dependency audits. Merge-queue checks are enabled through GitHub's `merge_group` event.

The full test workflow also runs every day at **01:25 Australia/Perth**. The Windows installer workflow builds a nightly package at **01:45 Australia/Perth** and runs its installer recovery self-tests. Scheduled installer builds do not publish a release.

The static-preview workflow builds the dashboard, Drawing workspace, OCR Studio, Settings and documentation. UI or documentation pull requests receive the `preview` label automatically and are published under `/pr-preview/<number>/`. PR previews are static and marked `noindex`.

## Automatic pull-request labels

The path-based labeler adds existing repository labels when relevant files change:

- `preview` for web UI, documentation or preview-builder changes.
- `python` for Python application, tooling or test changes.
- `github_actions` for workflow and automation configuration changes.
- `dependencies` for requirements, installer project or Dependabot changes.
- `accessibility` for UI and accessibility-test changes.
- `documentation` for documentation changes.

Labels are additive; the workflow does not remove manually applied labels such as `ai-review`.

## Optional NVIDIA NIM review

The AI reviewer is deliberately opt-in. It runs only when all of the following are true:

1. The pull request comes from a branch in this repository (fork pull requests are skipped).
2. The `ai-review` label is applied to the pull request.
3. The repository secret `NVIDIA_NIM_API_KEY` exists.
4. The repository variable `NVIDIA_NIM_MODEL` contains an exact model ID available to your NVIDIA API Catalog account.

### Configure it

In the repository settings, open **Secrets and variables → Actions**.

Create a repository secret named:

```text
NVIDIA_NIM_API_KEY
```

Create a repository variable named:

```text
NVIDIA_NIM_MODEL
```

Set the variable to the exact model identifier shown in the NVIDIA API Catalog. Do not put the API key in source files, workflow YAML, PR comments or chat messages.

The workflow calls NVIDIA's OpenAI-compatible hosted chat-completions endpoint at `https://integrate.api.nvidia.com/v1/chat/completions`. The PR diff is sent to NVIDIA for review. Although Planline is a public repository and the diff is already publicly visible, only enable this when that data-processing arrangement is acceptable.

The model receives the diff as untrusted text, has no repository checkout or command-execution capability, and receives no GitHub token. Its only output action is to create or update one advisory PR comment. It cannot approve, modify files, change labels, run commands or merge code. CI and human review remain authoritative. The review can be incomplete or wrong and may consume NVIDIA API quota or credits.

To request a review, apply the `ai-review` label. New commits to a labelled PR refresh the same comment rather than creating a new comment on every push. Remove the label to stop future runs.

## Release automation

The Windows installer release job accepts version tags in this format:

```text
planline-vMAJOR.MINOR.PATCH
```

Before publishing, it checks that:

- `packaging/windows/Planline.Setup.csproj` has matching `Version`, `AssemblyVersion` and `FileVersion` values.
- A matching curated notes file exists at `.github/releases/planline-vMAJOR.MINOR.PATCH.md`.
- The installer builds and passes its recovery self-tests.
- A SHA-256 checksum file is attached alongside `Planline-Setup.exe`.

A main-branch release can also be initiated by a commit message containing a marker such as `[release v0.1.3]`. The version in the marker must match the installer project and release-notes file. Ordinary pushes, pull requests, nightly builds and manual installer builds do not publish releases.

## Existing security automation

Planline also runs CodeQL, OSV-Scanner and OpenSSF Scorecard scans. Dependabot checks Python, GitHub Actions and .NET/NuGet dependencies on a weekly schedule.

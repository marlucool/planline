from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_full_planline_regression_runs_nightly_and_on_merge_queue() -> None:
    workflow = (ROOT / ".github" / "workflows" / "planline-tests.yml").read_text(encoding="utf-8")

    assert 'cron: "25 17 * * *"' in workflow
    assert "merge_group:" in workflow
    assert "types: [checks_requested]" in workflow
    assert "concurrency:" in workflow
    assert "github.event.pull_request.head.sha || github.sha" in workflow
    assert workflow.count("persist-credentials: false") == 3


def test_windows_installer_runs_a_nightly_non_release_smoke_build() -> None:
    workflow = (ROOT / ".github" / "workflows" / "windows-installer.yml").read_text(encoding="utf-8")
    event_section = workflow.split("permissions:", 1)[0]

    assert 'cron: "45 17 * * *"' in event_section
    assert not re.search(r"(?m)^  release:\s*$", event_section)
    assert "github.event_name != 'push' || github.ref != 'refs/heads/main' || contains(github.event.head_commit.message, '[release v')" in workflow
    assert "actions/checkout@v7" in workflow
    assert workflow.count("persist-credentials: false") == 2
    # A scheduled smoke build must never satisfy the publishing condition.
    release_section = workflow.split("  release:", 1)[1]
    release_condition = re.search(r"(?m)^    if: (.+)$", release_section)
    assert release_condition
    assert "startsWith(github.ref, 'refs/tags/planline-v')" in release_condition.group(1)
    assert "github.ref == 'refs/heads/main'" in release_condition.group(1)


def test_release_metadata_is_derived_from_a_strict_semver_tag_or_marker() -> None:
    workflow = (ROOT / ".github" / "workflows" / "windows-installer.yml").read_text(encoding="utf-8")

    assert "planline-v(?<version>[0-9]+\\.[0-9]+\\.[0-9]+)" in workflow
    assert r"\[release v(?<version>[0-9]+\.[0-9]+\.[0-9]+)\]" in workflow
    assert "Planline.Setup.csproj" in workflow
    assert "$projectVersion -ne $version" in workflow
    assert "AssemblyVersion" in workflow
    assert "FileVersion" in workflow
    assert '$notesPath = ".github/releases/$tag.md"' in workflow
    assert "Test-Path $notesPath -PathType Leaf" in workflow
    assert "tag_name: ${{ steps.release-metadata.outputs.tag }}" in workflow
    assert "body_path: ${{ steps.release-metadata.outputs.notes_path }}" in workflow
    assert "Planline v${{ steps.release-metadata.outputs.version }}" in workflow
    assert "v0.1.3" not in workflow

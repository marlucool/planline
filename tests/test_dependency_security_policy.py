from __future__ import annotations

import ast
from datetime import date
from pathlib import Path
import tomllib


def test_application_does_not_import_or_reference_pil_imagemath() -> None:
    """CVE-2026-137940 is temporarily waived only while ImageMath is unused.

    Remove this test and the pip-audit exception together once a fixed Pillow
    release is available and the dependency has been upgraded.
    """
    source_root = Path(__file__).resolve().parents[1] / "planline"
    violations: list[str] = []

    for path in sorted(source_root.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, UnicodeError, SyntaxError) as exc:
            violations.append(f"{path.relative_to(source_root)}: unable to inspect: {exc}")
            continue

        for node in ast.walk(tree):
            detail: str | None = None
            if isinstance(node, ast.Import):
                if any(alias.name == "PIL.ImageMath" for alias in node.names):
                    detail = "imports PIL.ImageMath"
            elif isinstance(node, ast.ImportFrom):
                if (
                    node.module == "PIL.ImageMath"
                    or (node.module == "PIL" and any(alias.name == "ImageMath" for alias in node.names))
                ):
                    detail = "imports PIL.ImageMath"
            elif isinstance(node, ast.Attribute) and node.attr == "ImageMath":
                detail = "references an ImageMath attribute"
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if "PIL.ImageMath" in node.value:
                    detail = "contains a dynamic PIL.ImageMath reference"

            if detail:
                violations.append(
                    f"{path.relative_to(source_root)}:{getattr(node, 'lineno', 1)}: {detail}"
                )

    assert not violations, (
        "Pillow CVE-2026-137940 is ignored by pip-audit only because Planline "
        "does not use PIL.ImageMath. Remove the exception or upgrade Pillow "
        "before introducing it:\n" + "\n".join(violations)
    )



def test_osv_pillow_exception_is_single_advisory_and_expires() -> None:
    """Keep the OSV exception exact, reviewable and time-limited."""
    root = Path(__file__).resolve().parents[1]
    config = tomllib.loads((root / "osv-scanner.toml").read_text(encoding="utf-8"))
    ignored = config.get("IgnoredVulns", [])

    assert len(ignored) == 1
    assert ignored[0]["id"] == "GHSA-rr9w-vmjp-9cg9"
    assert ignored[0]["effectiveUntil"] == date(2027, 1, 31)
    assert "ImageMath" in ignored[0]["reason"]
    assert config.get("PackageOverrides", []) == []

# Security policy and temporary dependency exceptions

## Temporary Pillow exception — GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940

**Status:** temporary, narrowly scoped CI audit exception.  
**Introduced:** 23 December 2026.  
**Review/expiry:** 31 January 2027.  
**Affected dependency:** Pillow 13.0.0, allowed by the current `>=13.0.0,<14.0` requirement ranges.  
**Upstream status:** the advisory lists 13.0.0 as the last affected version and no patched version.

The advisory concerns integer division/modulo overflow in Pillow's `PIL.ImageMath` operations for mode-I image data. A crash requires an application to invoke an ImageMath divide or modulo operation with a `-1` operand on untrusted mode-I image data. It is not a general waiver for Pillow, image decoding, TIFF parsing, or other Pillow advisories.

### Why CI has a temporary exception

Planline's application does not import or dynamically reference `PIL.ImageMath`. It uses Pillow for image metadata, decoding and other image operations, not the affected expression-evaluation operators. The AST regression test in `tests/test_dependency_security_policy.py` scans every Python source file under `planline/` and fails if an ImageMath import/reference is introduced.

- `osv-scanner.toml` ignores **only** `GHSA-rr9w-vmjp-9cg9` and sets a hard review/expiry date of 31 January 2027. OSV-Scanner also treats the CVE alias as the same advisory.
- The dependency-audit workflows ignore only `CVE-2026-137940` for pip-audit.
- No Pillow package-wide ignore or broad dependency override is permitted. All other advisories remain blocking.

This exception does **not** patch Pillow, prove the dependency is safe in arbitrary third-party code, or establish that the vulnerable functionality is unreachable in every future code path. Reassess the exception before expiry, even if no upstream fix is available.

### Removal criteria

1. Upgrade the runtime and development dependency sets to an upstream Pillow release that the advisory marks fixed.
2. Remove the advisory from `osv-scanner.toml` and remove the CVE identifier from both pip-audit workflow commands.
3. Remove the AST guard and this temporary exception section only after the fixed release is validated.
4. Re-run all supported Python versions, the Windows installer build, OCR tests, image/PDF import tests and dependency audits.

Do not add `PIL.ImageMath` usage while this exception exists. Re-check the upstream advisory and Pillow release status before 31 January 2027.

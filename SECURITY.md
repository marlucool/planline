# Security policy and temporary dependency exceptions

## Temporary Pillow exception — CVE-2026-137940

**Status:** temporary, narrowly scoped CI audit exception.  
**Introduced:** 23 December 2026.  
**Affected dependency:** Pillow 13.0.0, allowed by the current `>=13.0.0,<14.0` requirement ranges.  
**Upstream status at introduction:** the GitHub Security Advisory lists Pillow 13.0.0 and earlier as affected and does not list a patched version.

The advisory concerns integer division/modulo overflow in Pillow's `PIL.ImageMath` operations for mode-I image data. It is not a general waiver for Pillow, image decoding, TIFF parsing, or other Pillow advisories.

### Why CI ignores this one identifier

Planline's application does not import or dynamically reference `PIL.ImageMath`. The application uses Pillow for image metadata/decoding and other image operations, not the affected expression-evaluation operators. A dedicated AST regression test scans every Python source file under `planline/` and fails if an ImageMath import/reference is introduced.

Both dependency-audit workflows pass only `CVE-2026-137940` to `pip-audit --ignore-vuln`. Every other advisory remains blocking. The exception does **not** patch Pillow or establish that the vulnerable upstream code is safe in arbitrary third-party code.

### Removal criteria

1. Upgrade the runtime and development dependency sets to an upstream Pillow release that the advisory marks fixed.
2. Remove the CVE identifier from both workflow commands.
3. Remove the AST guard and this temporary exception section once the upgrade is validated.
4. Re-run all supported Python versions, the Windows installer build, OCR tests, image/PDF import tests and dependency audits.

Do not add `PIL.ImageMath` usage while this exception exists. Re-check the upstream advisory and Pillow release status whenever the dependency set changes.

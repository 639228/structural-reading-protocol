# Fixture sources and expected decisions

Publisher: 639228. The three JSON files in this directory are original artificial test inputs approved for distribution under the MVP MIT license. Their bodies contain text and a question. The expected decisions live in the smoke driver.

| File | Bytes | Smoke case and previously observed decision |
|---|---:|---|
| r8_no_start.json | 208 | B: NO_START |
| r8_start.json | 315 | A: NO_START |
| r8_violation.json | 454 | C and C-clean: HOLD |

See the MVP LICENSE and LICENSE_SCOPE.md. Historical case results do not establish results for a new release.

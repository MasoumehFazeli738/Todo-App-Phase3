# Phase 3 - Configuration Items (CI)

Project: Todo App - Baseline version: v1.0.0 - Date: 2026-12-27 - Team: Single member (Masoumeh Fazeli)

| ID | Configuration Item | Path | Type | Version |
|----|--------------------|------|------|---------|
| CI-01 | Application source code | app.py | Source Code | 1.0.0 |
| CI-02 | HTML templates | templates/ (base.html, index.html, edit.html) | Source Code | 1.0.0 |
| CI-03 | Stylesheet and client script | static/css/style.css, static/js/script.js | Source Code | 1.0.0 |
| CI-04 | Automated tests | tests/test_app.py | Test | 1.0.0 |
| CI-05 | Dependencies | requirements.txt | Build | 1.0.0 |
| CI-06 | Git ignore rules | .gitignore | Configuration | 1.0.0 |
| CI-07 | Phase 2 documentation | reports/*.docx | Documentation | 1.0.0 |
| CI-08 | Phase 3 documentation | docs/PHASE3_CONFIGURATION_ITEMS.md | Documentation | 1.0.0 |
| CI-09 | Git repository and history | GitHub repo + commit 3c486db + tag v1.0.0 | Version Control | 1.0.0 |

## Change Control Rules
1. No change is made directly on main; first an Issue is opened and an impact analysis is written.
2. Every change is developed on a separate branch (feature/... or task/...) and merged through a Pull Request.
3. Any database schema change must include a migration and a backward-compatibility test with existing data.
4. Every release is published with a tag (v1.0.0, v1.1.0) and Release Notes.
5. The team is a single member; the instructor was informed, and review is performed as documented self-review.

## Baseline
- Commit: 3c486db - chore(release): baseline Phase 2 software (v1.0.0)
- 17 files, 1995 lines
- Tests: 68 passed

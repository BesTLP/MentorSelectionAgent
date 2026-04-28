# Mentor Selection Agent Testing Guide

Use this guide to verify the plugin package after changes.

## Fast Verification

Run from the repository root:

```powershell
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m unittest discover -s 'plugins\mentor-selection-agent\tests' -v
```

Expected result: all tests pass.

Validate JSON files:

```powershell
$env:PYTHONIOENCODING='utf-8'
@'
import json
from pathlib import Path
for path in [
    Path('.agents/plugins/marketplace.json'),
    Path('plugins/mentor-selection-agent/.codex-plugin/plugin.json'),
    Path('plugins/mentor-selection-agent/schemas/stage-output.schema.json'),
    Path('plugins/mentor-selection-agent/schemas/case-manifest.schema.json'),
]:
    json.loads(path.read_text(encoding='utf-8'))
    print('OK', path)
'@ | & 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -
```

Check required companion Codex plugins:

```powershell
$env:PYTHONIOENCODING='utf-8'
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' `
  'plugins\mentor-selection-agent\scripts\mentor_selection_cli.py' `
  check-plugin-dependencies --json
```

Expected result: `ok` is `true`, and both `browser-use` and `superpowers` appear under `installed`. If either is missing, rerun with `--install` for best-effort auto-install. If the current Codex build does not expose a plugin install command, install Browser Use and Superpowers in Codex before running mentor search.

Generate human review Markdown plus interactive HTML:

```powershell
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' `
  'plugins\mentor-selection-agent\scripts\mentor_selection_cli.py' `
  human-review-pack `
  --stage-output 'cases\example-case\stages\candidate_pool.json' `
  --output 'cases\example-case\human-review.md' `
  --html-output 'cases\example-case\human-review.html'
```

Apply the submitted review JSON before final workbook generation:

```powershell
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' `
  'plugins\mentor-selection-agent\scripts\mentor_selection_cli.py' `
  apply-human-review-submission `
  --stage-output 'cases\example-case\stages\human_review.json' `
  --submission-json 'cases\example-case\human-review-submission.json' `
  --output 'cases\example-case\stages\human_review.confirmed.json'
```

For direct click-to-submit review, run the local review server and open the printed URL in Codex/browser preview:

```powershell
python 'plugins\mentor-selection-agent\scripts\mentor_selection_cli.py' `
  open-human-review `
  --stage-output 'cases\example-case\stages\human_review.json' `
  --output 'cases\example-case\stages\human_review.confirmed.json' `
  --json
```

The command uses the current Python interpreter, chooses an available local port, writes a session JSON next to the confirmed output, and prints a URL such as `http://127.0.0.1:54321/human-review`. Open that URL in Codex with `@browser-use`.

Scan historical workbook headers:

```powershell
$env:PYTHONIOENCODING='utf-8'
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' `
  'plugins\mentor-selection-agent\scripts\mentor_selection_cli.py' `
  scan-headers 'plugins\mentor-selection-agent\knowledge\historical-results\2026.1'
```

Expected result: `unique_normalized_variants` is `1`; the file count should match the current historical workbook corpus.

Build mentor and student management copies:

```powershell
$env:PYTHONIOENCODING='utf-8'
python "plugins\mentor-selection-agent\scripts\mentor_selection_cli.py" build-knowledge-management --json
```

Expected result: `_manifest.json` files are written under `knowledge/mentor-management/` and `knowledge/student-management/`; `knowledge/mentor-management/_index.json` and `_index.xlsx` are written with one row per mentor hit; historical source workbooks remain unchanged, while mentor management copies use the latest 13-column template format.

Normalize source total workbook format when `knowledge/source-workbooks/总表` itself needs to be opened and browsed:

```powershell
$env:PYTHONIOENCODING='utf-8'
python "plugins\mentor-selection-agent\scripts\mentor_selection_cli.py" `
  format-source-workbooks `
  --source-root "plugins\mentor-selection-agent\knowledge\source-workbooks\总表" `
  --in-place `
  --json
```

Expected result: every total table is projected to the canonical 13 columns and styled from `mentor-selection-workbook-cn/assets/latest-template.xlsx`; legacy extra-column text is retained inside the mapped canonical column.

Search the mentor total-table index before opening regional workbooks:

```powershell
$env:PYTHONIOENCODING='utf-8'
python "plugins\mentor-selection-agent\scripts\mentor_selection_cli.py" `
  search-mentor-management-index `
  --query "communication AI" `
  --json
```

Expected result: hits include `mentor_name`, `output_path`, `source_path`, and `source_row`, so follow-up search can open the narrowed management workbook/source row instead of full-scanning every regional total table.

## CLI Smoke Test

```powershell
$env:PYTHONIOENCODING='utf-8'
$tmp = Join-Path $env:TEMP ('mentor-case-' + [guid]::NewGuid().ToString())
[System.IO.Directory]::CreateDirectory($tmp) | Out-Null
$brief = Join-Path $tmp 'brief.md'
Set-Content -Path $brief -Value '学生：测试；方向：英语教育交叉心理学；目标：PhD。' -Encoding UTF8

& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' `
  'plugins\mentor-selection-agent\scripts\mentor_selection_cli.py' `
  init-case --case-id smoke --brief-file $brief --cases-root $tmp

$manifest = Join-Path $tmp 'smoke\case_manifest.json'

& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' `
  'plugins\mentor-selection-agent\scripts\mentor_selection_cli.py' `
  validate-manifest $manifest

& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' `
  'plugins\mentor-selection-agent\scripts\mentor_selection_cli.py' `
  advance --manifest $manifest --to-state requirement_analysis --note smoke

& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' `
  'plugins\mentor-selection-agent\scripts\mentor_selection_cli.py' `
  advance --manifest $manifest --to-state waiting_requirement_confirmation --note smoke

& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' `
  'plugins\mentor-selection-agent\scripts\mentor_selection_cli.py' `
  confirm-requirements --manifest $manifest --note 'confirmed in chat'

& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' `
  'plugins\mentor-selection-agent\scripts\mentor_selection_cli.py' `
  advance --manifest $manifest --to-state candidate_selection --note smoke

Remove-Item -Path $tmp -Recurse -Force
```

Expected result: manifest initializes, validates, advances to `requirement_analysis`, waits for confirmation, records confirmation, and then advances to `candidate_selection`.

## Manual Acceptance Tests

- In Codex, confirm the `mentor-selection-agent` plugin appears from `.agents/plugins/marketplace.json`.
- Trigger `$mentor-selection-agent` and verify it routes to the specialist skills instead of doing all work in one prompt.
- Trigger `$mentor-workbook-generation` and confirm it explicitly reuses `$mentor-selection-workbook-cn`.
- Give a source-evidence task with RP wording and verify RP is marked `verbatim`.
- Give a language-score source and verify IELTS/TOEFL are marked `normalized_from_source`.
- Give an interdisciplinary case such as law plus psychology and verify requirement analysis asks whether the student has enough evidence to shift main discipline.

## Known Limits

- The plugin does not call an external LLM API; Codex is the reasoning executor.
- The CLI validates contracts and state. It does not independently research websites.
- End-to-end real case quality still requires a Codex run through all specialist skills plus human confirmation gates.

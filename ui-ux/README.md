# The UI and UX list

`lines.jsonl` holds the 248 lines of the UI and UX list, one JSON record per line, in the list's own order (P13 comes before P12, as in the list). Later work reads it: the house rule file, a code scan, a browser probe, a reviewer's question list.

Each record:

| Field | What it holds |
| --- | --- |
| `id` | The line's number, such as `A1`. Its letter is its group. |
| `group`, `group_name` | The group, A to T, and its name. |
| `text` | The line's words, copied exactly. |
| `kinds` | One or more of: Ask, Rule, Scan, Probe, Eye, Person, Report check. |
| `fits` | All, Phone or Desk. |
| `from` | The source, as the list writes it. |
| `sure` | One or more marks: R, C, F, E, H. |
| `check` | Optional, for later: the name of the check that holds a Scan or Probe line. |

`lint.py` reads the file and fails on a bad line: a number used twice, a missing kind, fit or source, a kind not in its `KINDS` list, an unknown field, or a private mark. Run it with `python ui-ux/lint.py`. It also runs in `python -m pytest` and `python scripts/selfcheck.py`.

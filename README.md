# evaldeck

Did the new prompt fix a case, or just break a different one?

Evaldeck checks saved AI outputs against explicit contracts, tracks missing outputs,
and compares baseline and candidate results case by case. It runs locally with the
Python standard library and never calls a model provider.

## Run

Python 3.11 or newer. No dependencies to install.

```bash
python -m evaldeck run cases.jsonl baseline.jsonl --output baseline-report.json
python -m evaldeck run cases.jsonl candidate.jsonl --output candidate-report.json
python -m evaldeck compare baseline-report.json candidate-report.json --fail-on-regression
python -m unittest -v
```

Windows users can substitute `py`; macOS/Linux users can substitute `python3`.
An optional `python -m pip install -e .` installs the `evaldeck` command.

## Data format

Cases are JSONL records with an ID and one or more rules:

```json
{"id":"animal","prompt":"Return the name only","rules":{"exact":"Pixel"}}
```

Outputs are separate JSONL records:

```json
{"id":"animal","output":"Pixel","latency_ms":42}
```

`prompt` is documentation for your own runner. Evaldeck reads the saved output;
it does not execute that prompt. Latency is optional metadata supplied by your
runner, not time measured by Evaldeck.

## Supported checks

| Rule | Behavior |
| --- | --- |
| `exact` | Exact, case-sensitive string comparison |
| `contains_all` | Case-insensitive substring checks for each supplied term |
| `forbidden` | Fail if any case-insensitive substring appears |
| `json_keys` | Require a valid JSON object containing these top-level keys |
| `max_words` | Maximum whitespace-separated word count |

The JSON check is intentionally limited; it is not a full JSON Schema validator.
Substring checks can match inside a longer word. They do not establish semantic
correctness, citation support or factual truth.

## Reports and CI gates

Reports contain coverage, case pass rate, a Wilson 95% interval, rule failures,
optional p95 supplied latency and individual outcomes. Missing outputs fail and
remain in the denominator. Unknown/duplicate IDs and invalid rule definitions
are rejected so a partial run cannot silently improve its score.

```bash
python -m evaldeck run cases.jsonl candidate.jsonl --minimum-pass-rate 0.9
```

Exit code 0 means the configured gate passed, 1 means it failed, and 2 means an
input/validation error. `compare --fail-on-regression` fails on any previously
passing case that now fails, even if aggregate pass rate stays the same.
Reports being compared must contain exactly the same case IDs.

The four demo cases and their outputs are handwritten synthetic fixtures. They
illustrate a 50% to 100% pass-rate change; they do not benchmark any AI model.
The Wilson interval assumes approximately independent binary outcomes and may
understate uncertainty for highly correlated cases.

## Tests

Eleven tests cover missing outputs, every rule, invalid JSON, duplicate IDs,
latency checks, confidence bounds and paired regressions with unchanged aggregates.
Local validation used Python 3.12. CI runs the same suite.

## Next

- Add optional provider adapters that save outputs in the existing format.
- Add human-reviewed factuality annotations as a separate metric.
- Export an HTML comparison with per-case differences.

MIT license.

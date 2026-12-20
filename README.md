# ISO 27001 to SOC 2 Control Crosswalk and Readiness Dashboard

A small Python tool that maps ISO/IEC 27001:2022 controls to SOC 2 Trust Services Criteria, scores how ready each SOC 2 criterion is from the status of the ISO controls behind it, and produces CSV reports and an HTML dashboard.

I built it as a personal GRC engineering project to practise control mapping, gap analysis and compliance reporting. It uses only the Python standard library, so there is nothing to install.

## What it does

1. Reads a crosswalk of ISO 27001 controls and the SOC 2 criteria each one supports.
2. Reads the implementation status and evidence availability of each ISO control.
3. Scores every SOC 2 criterion from the ISO controls mapped to it.
4. Flags unmapped criteria, unimplemented controls and implemented controls with no evidence.
5. Writes `coverage_report.csv`, `control_crosswalk.csv` and `dashboard.html`.

## Files

| File | Purpose |
|---|---|
| `mapper.py` | The script |
| `control_mapping.csv` | Crosswalk: ISO control to SOC 2 criteria (57 controls) |
| `control_status.csv` | Implementation status and evidence per control (sample data) |
| `output/` | Generated reports and dashboard |

## How to run

```
python3 mapper.py
```

Options:

```
python3 mapper.py --mapping control_mapping.csv --status control_status.csv \
                  --out-dir output --org-name "My Organisation"
```

Then open `output/dashboard.html` in a browser.

## Scoring

| Control state | Score |
|---|---|
| Implemented, evidence available | 100% |
| Implemented, no evidence | 50% |
| Partially implemented | 50% |
| Not implemented or not assessed | 0% |
| Not applicable | left out |

A SOC 2 criterion's readiness is the average score of the applicable ISO controls mapped to it. A criterion is rated Ready at 80% or above, Needs work from 50%, and Gap below 50%. Criteria with no mapped control are shown as Unmapped.

Implemented controls without evidence only earn half credit because an auditor cannot test a control that has no evidence.

## Important limitations

- **The crosswalk is a starter mapping, not an official one.** It covers 53 Annex A controls and 4 ISMS clauses of ISO/IEC 27001:2022. Check each mapping against the official ISO/IEC 27001:2022 text and the AICPA Trust Services Criteria before relying on it. One ISO control often supports several SOC 2 criteria, and the reverse is also true, so mappings involve judgement.
- **The status file is sample data** for a fictional organisation. Replace `control_status.csv` with real assessment results to use the tool.
- Four SOC 2 criteria (CC2.1, CC3.3, CC3.4, CC5.2) have no mapped control yet. The dashboard shows them as Unmapped.
- The scoring is a simple readiness indicator. It is not an audit opinion.

## Ideas for extending it

- Add more ISO controls (the full Annex A has 93) and ISO/IEC 42001 controls.
- Add PCI DSS or NIST CSF 2.0 columns to the crosswalk.
- Pull evidence status automatically from a GRC tool or cloud API instead of a CSV.
- Add a remediation tracker with owners and due dates.

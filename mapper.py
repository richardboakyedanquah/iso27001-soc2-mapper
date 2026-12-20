#!/usr/bin/env python3
"""
ISO/IEC 27001 to SOC 2 control crosswalk and readiness dashboard.

What it does
------------
1. Reads a crosswalk (control_mapping.csv): which SOC 2 Trust Services
   Criteria each ISO/IEC 27001:2022 control supports.
2. Reads the implementation status of each ISO control (control_status.csv).
3. Scores every SOC 2 criterion from the status of the ISO controls mapped to it.
4. Writes two CSV reports and a self-contained HTML dashboard.

Only the Python standard library is used.

Usage
-----
    python3 mapper.py
    python3 mapper.py --org-name "My Organisation" --out-dir output
"""

import argparse
import csv
import html
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

# SOC 2 Trust Services Criteria (2017, revised points of focus 2022).
# Category code -> (category name, list of criteria IDs).
SOC2_CATEGORIES = {
    "CC1": ("Control Environment", ["CC1.1", "CC1.2", "CC1.3", "CC1.4", "CC1.5"]),
    "CC2": ("Communication and Information", ["CC2.1", "CC2.2", "CC2.3"]),
    "CC3": ("Risk Assessment", ["CC3.1", "CC3.2", "CC3.3", "CC3.4"]),
    "CC4": ("Monitoring Activities", ["CC4.1", "CC4.2"]),
    "CC5": ("Control Activities", ["CC5.1", "CC5.2", "CC5.3"]),
    "CC6": (
        "Logical and Physical Access Controls",
        ["CC6.1", "CC6.2", "CC6.3", "CC6.4", "CC6.5", "CC6.6", "CC6.7", "CC6.8"],
    ),
    "CC7": ("System Operations", ["CC7.1", "CC7.2", "CC7.3", "CC7.4", "CC7.5"]),
    "CC8": ("Change Management", ["CC8.1"]),
    "CC9": ("Risk Mitigation", ["CC9.1", "CC9.2"]),
    "A1": ("Availability", ["A1.1", "A1.2", "A1.3"]),
    "C1": ("Confidentiality", ["C1.1", "C1.2"]),
}
ALL_CRITERIA = {c for _, ids in SOC2_CATEGORIES.values() for c in ids}

# How much credit each implementation status earns.
STATUS_SCORE = {
    "implemented": 1.0,
    "partially implemented": 0.5,
    "not implemented": 0.0,
    "not assessed": 0.0,
}
NOT_APPLICABLE = "not applicable"
READY_THRESHOLD = 0.8      # score at or above this -> "Ready"
NEEDS_WORK_THRESHOLD = 0.5  # score at or above this -> "Needs work", else "Gap"


def read_csv(path, required_columns):
    """Read a CSV file and check that the expected columns exist."""
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in required_columns if c not in (reader.fieldnames or [])]
        if missing:
            sys.exit(f"{path}: missing column(s): {', '.join(missing)}")
        return list(reader)


def control_score(status, evidence):
    """Return a score from 0 to 1, or None when the control is not applicable.

    An 'Implemented' control without evidence only earns half credit,
    because an auditor cannot test a control that has no evidence.
    """
    key = status.strip().lower()
    if key == NOT_APPLICABLE:
        return None
    if key not in STATUS_SCORE:
        sys.exit(f"Unknown status '{status}'. Use: Implemented, Partially implemented, "
                 "Not implemented, Not applicable.")
    score = STATUS_SCORE[key]
    if key == "implemented" and evidence.strip().lower() != "yes":
        score = 0.5
    return score


def build_controls(mapping_rows, status_rows):
    """Join the crosswalk with the status data, one dict per ISO control."""
    status_by_id = {row["iso_control_id"].strip(): row for row in status_rows}
    mapped_ids = {row["iso_control_id"].strip() for row in mapping_rows}

    for extra in sorted(set(status_by_id) - mapped_ids):
        print(f"Warning: {extra} is in the status file but not in the mapping; ignored.")

    controls = []
    for row in mapping_rows:
        control_id = row["iso_control_id"].strip()
        criteria = [c.strip() for c in row["soc2_criteria"].split(";") if c.strip()]
        unknown = [c for c in criteria if c not in ALL_CRITERIA]
        if unknown:
            sys.exit(f"{control_id}: unknown SOC 2 criteria {', '.join(unknown)}")

        status_row = status_by_id.get(control_id)
        if status_row is None:
            print(f"Warning: no status for {control_id}; treated as 'Not assessed'.")
            status, evidence, owner = "Not assessed", "No", ""
        else:
            status = status_row["status"].strip()
            evidence = status_row["evidence_available"].strip()
            owner = status_row.get("owner", "").strip()

        controls.append({
            "id": control_id,
            "name": row["iso_control_name"].strip(),
            "theme": row["iso_theme"].strip(),
            "criteria": criteria,
            "status": status,
            "evidence": evidence,
            "owner": owner,
            "score": control_score(status, evidence),
        })
    return controls


def rate(score):
    if score >= READY_THRESHOLD:
        return "Ready"
    if score >= NEEDS_WORK_THRESHOLD:
        return "Needs work"
    return "Gap"


def build_criteria_report(controls):
    """Score each SOC 2 criterion from the ISO controls mapped to it."""
    by_criterion = defaultdict(list)
    for control in controls:
        for criterion in control["criteria"]:
            by_criterion[criterion].append(control)

    report = []
    for category, (category_name, criteria_ids) in SOC2_CATEGORIES.items():
        for criterion in criteria_ids:
            mapped = by_criterion.get(criterion, [])
            scored = [c["score"] for c in mapped if c["score"] is not None]
            if not mapped:
                score, rating = None, "Unmapped"
            elif not scored:
                score, rating = None, "Not applicable"
            else:
                score = sum(scored) / len(scored)
                rating = rate(score)
            report.append({
                "criterion": criterion,
                "category": category,
                "category_name": category_name,
                "iso_controls": [c["id"] for c in mapped],
                "applicable": len(scored),
                "score": score,
                "rating": rating,
            })
    return report


def category_summary(report):
    """Average score and mapping coverage for each SOC 2 category."""
    summary = []
    for category, (name, criteria_ids) in SOC2_CATEGORIES.items():
        rows = [r for r in report if r["category"] == category]
        scored = [r["score"] for r in rows if r["score"] is not None]
        mapped = [r for r in rows if r["rating"] != "Unmapped"]
        summary.append({
            "category": category,
            "name": name,
            "criteria": len(rows),
            "mapped": len(mapped),
            "score": (sum(scored) / len(scored)) if scored else None,
        })
    return summary


def write_csv_reports(controls, report, out_dir):
    with open(out_dir / "coverage_report.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["soc2_criterion", "category", "mapped_iso_controls",
                         "applicable_controls", "readiness_score", "rating"])
        for r in report:
            writer.writerow([
                r["criterion"], r["category_name"], "; ".join(r["iso_controls"]),
                r["applicable"], "" if r["score"] is None else f"{r['score']:.2f}",
                r["rating"],
            ])

    with open(out_dir / "control_crosswalk.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["iso_control_id", "iso_control_name", "iso_theme",
                         "soc2_criteria", "status", "evidence_available",
                         "owner", "score"])
        for c in controls:
            writer.writerow([
                c["id"], c["name"], c["theme"], "; ".join(c["criteria"]),
                c["status"], c["evidence"], c["owner"],
                "" if c["score"] is None else f"{c['score']:.2f}",
            ])


CSS = """
body{font-family:Arial,Helvetica,sans-serif;margin:0;background:#f6f8fa;color:#1f2328}
main{max-width:1000px;margin:0 auto;padding:24px 16px 48px}
h1{margin:0 0 4px;font-size:26px}
h2{margin:32px 0 12px;font-size:19px}
.sub{color:#57606a;margin:0 0 20px}
.cards{display:flex;flex-wrap:wrap;gap:12px}
.card{flex:1 1 180px;background:#fff;border:1px solid #d0d7de;border-radius:8px;padding:14px}
.card .num{font-size:28px;font-weight:bold}
.card .lbl{color:#57606a;font-size:13px}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #d0d7de}
th,td{padding:8px 10px;text-align:left;border-bottom:1px solid #eaeef2;font-size:14px;vertical-align:top}
th{background:#eaeef2}
.bar{background:#eaeef2;border-radius:4px;height:14px;width:100%}
.bar span{display:block;height:14px;border-radius:4px;background:#1f6feb}
.chip{display:inline-block;padding:2px 8px;border-radius:10px;font-size:12px;font-weight:bold}
.Ready{background:#dafbe1;color:#116329}
.Needs-work{background:#fff8c5;color:#7d4e00}
.Gap{background:#ffebe9;color:#a0111f}
.Unmapped,.Not-applicable{background:#eaeef2;color:#424a53}
.note{background:#fff8c5;border:1px solid #d4a72c;border-radius:8px;padding:12px;font-size:14px}
"""


def chip(rating):
    return f'<span class="chip {rating.replace(" ", "-")}">{html.escape(rating)}</span>'


def pct(score):
    return "n/a" if score is None else f"{round(score * 100)}%"


def build_dashboard(controls, report, summary, org_name):
    mapped_criteria = [r for r in report if r["rating"] != "Unmapped"]
    scored = [r["score"] for r in report if r["score"] is not None]
    overall = sum(scored) / len(scored) if scored else None
    evidence_gaps = [c for c in controls
                     if c["status"].lower() == "implemented"
                     and c["evidence"].lower() != "yes"]
    open_items = [c for c in controls
                  if c["status"].lower() in ("not implemented", "not assessed")]

    cards = [
        (str(len(controls)), "ISO controls in the crosswalk"),
        (f"{len(mapped_criteria)} of {len(report)}", "SOC 2 criteria mapped"),
        (pct(overall), "Average readiness (mapped criteria)"),
        (str(len(evidence_gaps)), "Implemented controls missing evidence"),
    ]
    cards_html = "".join(
        f'<div class="card"><div class="num">{html.escape(n)}</div>'
        f'<div class="lbl">{html.escape(label)}</div></div>' for n, label in cards)

    cat_rows = ""
    for s in summary:
        width = 0 if s["score"] is None else round(s["score"] * 100)
        cat_rows += (
            f"<tr><td>{html.escape(s['category'])} {html.escape(s['name'])}</td>"
            f"<td>{s['mapped']} of {s['criteria']}</td>"
            f"<td>{pct(s['score'])}</td>"
            f'<td><div class="bar"><span style="width:{width}%"></span></div></td></tr>')

    crit_rows = ""
    for r in report:
        crit_rows += (
            f"<tr><td>{html.escape(r['criterion'])}</td>"
            f"<td>{html.escape(r['category_name'])}</td>"
            f"<td>{html.escape(', '.join(r['iso_controls']) or 'none')}</td>"
            f"<td>{pct(r['score'])}</td><td>{chip(r['rating'])}</td></tr>")

    def control_table(rows, empty):
        if not rows:
            return f"<p>{html.escape(empty)}</p>"
        body = "".join(
            f"<tr><td>{html.escape(c['id'])}</td><td>{html.escape(c['name'])}</td>"
            f"<td>{html.escape(c['status'])}</td><td>{html.escape(c['evidence'])}</td>"
            f"<td>{html.escape(c['owner'])}</td></tr>" for c in rows)
        return ("<table><tr><th>Control</th><th>Name</th><th>Status</th>"
                f"<th>Evidence</th><th>Owner</th></tr>{body}</table>")

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ISO 27001 to SOC 2 Readiness Dashboard</title>
<style>{CSS}</style></head><body><main>
<h1>ISO 27001 to SOC 2 Readiness Dashboard</h1>
<p class="sub">{html.escape(org_name)} | Generated {date.today().isoformat()}</p>
<div class="cards">{cards_html}</div>
<h2>Readiness by SOC 2 category</h2>
<table><tr><th>Category</th><th>Criteria mapped</th><th>Readiness</th><th>Progress</th></tr>
{cat_rows}</table>
<h2>Readiness by SOC 2 criterion</h2>
<table><tr><th>Criterion</th><th>Category</th><th>Mapped ISO controls</th>
<th>Readiness</th><th>Rating</th></tr>{crit_rows}</table>
<h2>Controls not implemented</h2>
{control_table(open_items, "No controls are marked as not implemented.")}
<h2>Implemented controls missing evidence</h2>
{control_table(evidence_gaps, "Every implemented control has evidence.")}
<h2>How to read this</h2>
<p class="note">Scoring: Implemented with evidence = 100%, Implemented without evidence or
Partially implemented = 50%, Not implemented = 0%. Not applicable controls are left out.
A criterion's readiness is the average of its mapped controls. "Unmapped" means no
control in the crosswalk file supports that criterion, so it needs more mapping work.
The crosswalk is a starter mapping and the status data may be sample data: check both
against the official ISO and AICPA documents before using the results.</p>
</main></body></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mapping", default="control_mapping.csv")
    parser.add_argument("--status", default="control_status.csv")
    parser.add_argument("--out-dir", default="output")
    parser.add_argument("--org-name", default="Demo Organization (sample data)")
    args = parser.parse_args()

    mapping_rows = read_csv(args.mapping, ["iso_control_id", "iso_control_name",
                                           "iso_theme", "soc2_criteria"])
    status_rows = read_csv(args.status, ["iso_control_id", "status", "evidence_available"])

    controls = build_controls(mapping_rows, status_rows)
    report = build_criteria_report(controls)
    summary = category_summary(report)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv_reports(controls, report, out_dir)
    (out_dir / "dashboard.html").write_text(
        build_dashboard(controls, report, summary, args.org_name), encoding="utf-8")

    unmapped = [r["criterion"] for r in report if r["rating"] == "Unmapped"]
    print(f"Controls: {len(controls)} | criteria mapped: "
          f"{len(report) - len(unmapped)} of {len(report)}")
    if unmapped:
        print("Unmapped SOC 2 criteria:", ", ".join(unmapped))
    print(f"Reports written to {out_dir}/")


if __name__ == "__main__":
    main()

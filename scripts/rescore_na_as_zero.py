"""Rescore saved comparisons with NA equivalent to 0; preserve unanswered."""
import argparse
import csv
import json
from pathlib import Path

from compare_failed26 import code, score


FIELDS = ("qwen_final", "qwen_proposed", "deepseek_final", "deepseek_proposed")


def normalize(value):
    value = code(value)
    return "0" if value == "NA" else value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    run = args.run.resolve()
    output = run / "na_as_zero"
    output.mkdir(exist_ok=True)
    report = {"method": "Normalize NA to 0 in both gold and predictions. UNANSWERED stays distinct and incorrect. No new model calls; original outputs unchanged.",
              "results": {}, "newly_correct": {}}
    for group, filename, expected in (("rerun_26", "comparison_26.json", 26),
                                       ("full_30_with_4_carried", "comparison_30_with_carried.json", 30)):
        rows = json.loads((run / filename).read_text())
        assert len(rows) == expected
        normalized, exports = [], []
        changes = {field: [] for field in FIELDS}
        for row in rows:
            item = {key: row[key] for key in ("pdf", "order", "question_id")}
            export = {**item, "qwen_origin": row.get("qwen_origin", "fresh_26_rerun"),
                      "gold_original": row["gold"], "gold_normalized": normalize(row["gold"])}
            item["gold"] = normalize(row["gold"])
            for field in FIELDS:
                item[field] = normalize(row[field])
                matched = item[field] == item["gold"]
                export.update({field + "_original": row[field], field + "_normalized": item[field],
                               field + "_correct": matched})
                if matched and code(row[field]) != code(row["gold"]):
                    changes[field].append({key: row[key] for key in ("pdf", "question_id")})
                assert (item[field] == "UNANSWERED") == (code(row[field]) == "UNANSWERED")
            normalized.append(item)
            exports.append(export)
        report["results"][group] = {
            field: {pdf: score([r for r in normalized if pdf == "combined" or r["pdf"] == pdf], field)
                    for pdf in ("4", "5", "combined")}
            for field in FIELDS}
        report["newly_correct"][group] = changes
        with (output / (group + ".csv")).open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(exports[0]))
            writer.writeheader()
            writer.writerows(exports)
    (output / "accuracy_metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    for group, fields in report["results"].items():
        for field, pdfs in fields.items():
            print(group, field, json.dumps({pdf: {key: stats[key] for key in ("correct", "total", "answered", "accuracy_all_items")}
                                          for pdf, stats in pdfs.items()}, ensure_ascii=False))
    print("NEWLY_CORRECT", json.dumps(report["newly_correct"]["rerun_26"], ensure_ascii=False))
    print("OUTPUT", output)


if __name__ == "__main__":
    main()

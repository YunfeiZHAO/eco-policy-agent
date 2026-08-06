import csv
import json
import re

INPUT_CSV = "experiments/gt.csv"
OUTPUT_JSONL = "experiments/gt.jsonl"

CATEGORY_MAP = {
    4: "Provision existence",
    5: "Provision existence",
    6: "Provision existence",
    7: "Provision existence",
    8: "Provision existence",
    9: "Legalization",
    10: "Legalization",
    11: "Legalization",
    12: "Legalization",
    13: "Legalization",
    14: "Scope / qualification",
    15: "Scope / qualification",
    16: "Scope / qualification",
    17: "Scope / qualification",
    18: "Scope / qualification",
}

QUESTION_COL_START = 4
QUESTION_COL_END = 18  # inclusive


def clean(text):
    return re.sub(r"\s+", " ", text.strip()) if text else ""


def parse_answer(val):
    val = val.strip()
    if val == "":
        return None
    try:
        return int(val)
    except ValueError:
        return val


with open(INPUT_CSV, newline="", encoding="cp1252") as f:
    reader = csv.reader(f)
    rows = list(reader)

# Row 0 (index 0): category spans
# Row 1 (index 1): question texts (may span multiple raw lines due to quoted cells)
# Find the question header row: first row where col 4 starts with a question id pattern
questions = []
question_row_idx = None
for i, row in enumerate(rows):
    if len(row) > 4 and re.match(r"\d+\.\d+", row[4].strip()):
        question_row_idx = i
        break

if question_row_idx is None:
    raise ValueError("Could not find question header row")

q_row = rows[question_row_idx]
for col in range(QUESTION_COL_START, QUESTION_COL_END + 1):
    text = clean(q_row[col]) if col < len(q_row) else ""
    # Extract question id prefix (e.g. "1.1.1")
    m = re.match(r"(\d[\d.]+)\s+(.*)", text, re.DOTALL)
    if m:
        qid = m.group(1).rstrip(".")
        qtext = clean(m.group(2))
    else:
        qid = str(col)
        qtext = text
    questions.append({"id": qid, "question": qtext, "category": CATEGORY_MAP.get(col, "")})

# Parse treaty blocks: look for rows where col[0] is non-empty and col[3] == "Agent answer"
records = []
i = question_row_idx + 1
while i < len(rows):
    row = rows[i]
    # Detect treaty header row: col[3] == "Agent answer" and col[0] non-empty
    if len(row) > 3 and row[3].strip() == "Agent answer" and row[0].strip():
        treaty_name = clean(row[0])
        year = clean(row[1])
        countries = [c.strip() for c in row[2].split(",") if c.strip()]

        # Next row should be standard answer
        std_row = rows[i + 1] if i + 1 < len(rows) else []
        # Next row after that should be relevance chunk
        chunk_row = rows[i + 2] if i + 2 < len(rows) else []

        std_answers = []
        rel_chunks = []
        for col in range(QUESTION_COL_START, QUESTION_COL_END + 1):
            std_answers.append(parse_answer(std_row[col]) if col < len(std_row) else None)
            rel_chunks.append(clean(chunk_row[col]) if col < len(chunk_row) else "")

        qa_pairs = []
        for j, q in enumerate(questions):
            qa_pairs.append({
                "question_id": q["id"],
                "question": q["question"],
                "category": q["category"],
                "standard_answer": std_answers[j],
                "relevance_chunk": rel_chunks[j],
            })

        records.append({
            "treaty": treaty_name,
            "year": year,
            "countries": countries,
            "questions": qa_pairs,
        })
        i += 3
    else:
        i += 1

with open(OUTPUT_JSONL, "w", encoding="utf-8") as out:
    for rec in records:
        out.write(json.dumps(rec, ensure_ascii=False) + "\n")

print(f"Written {len(records)} records to {OUTPUT_JSONL}")
for r in records:
    print(f"  {r['treaty'][:60]} ({r['year']}) — {len(r['questions'])} questions")

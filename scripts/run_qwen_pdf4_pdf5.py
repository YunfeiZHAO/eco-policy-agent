"""Run isolated PDF 4 and PDF 5 Qwen batches; retain logs and all results."""
from pathlib import Path
import argparse
from datetime import datetime
import json
import subprocess
import sys
import time

parser = argparse.ArgumentParser()
parser.add_argument("--failed-from", type=Path)
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
output = root / "runs" / ("pdf4_pdf5_qwen_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
output.mkdir(parents=True, exist_ok=False)
print("COMBINED_OUTPUT", output, flush=True)
processes = {}
logs = {}
for number in ("4", "5"):
    logs[number] = (output / ("pdf" + number + ".log")).open("w")
    command = [sys.executable, "-u", str(root / "scripts/run_pdf_qwen_ordered_audit.py"),
               "--pdf", number, "--output", str(output / ("pdf" + number))]
    if args.failed_from:
        command += ["--failed-from", str(args.failed_from.resolve())]
    processes[number] = subprocess.Popen(command, stdout=logs[number], stderr=subprocess.STDOUT)
last = {}
while processes:
    for number, process in list(processes.items()):
        summary = output / ("pdf" + number) / "summary.json"
        rows = json.loads(summary.read_text()) if summary.exists() else []
        progress = len(rows)
        if last.get(number) != progress:
            manifest_path = output / ("pdf" + number) / "manifest.json"
            expected = len(json.loads(manifest_path.read_text())["question_order"]) if manifest_path.exists() else "selected"
            print("PDF", number, "completed", progress, "/", expected, flush=True)
            for row in rows[last.get(number, 0):]:
                print("RESULT", number, row["question_id"], row["final_code"], row["status"], flush=True)
            last[number] = progress
        status = process.poll()
        if status is not None:
            logs[number].close()
            print("PDF_EXIT", number, status, flush=True)
            del processes[number]
    if processes:
        time.sleep(5)
print("ALL_FINISHED", output, flush=True)

#!/usr/bin/env python3
"""Run reproducible offline checks and save the actual logs and source changes."""
from datetime import datetime, timezone
from pathlib import Path
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT.parent / "1012version demo"
OUTPUT = ROOT / "validation"
OUTPUT.mkdir(exist_ok=True)
os.environ["PYTHONPATH"] = str(ROOT / "src")
sys.path.insert(0, str(ROOT / "src"))


def run(name, command, cwd):
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
    result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True)
    output = result.stdout + result.stderr
    (OUTPUT / f"{name}.log").write_text(output)
    print(name, "PASS" if result.returncode == 0 else "FAIL", flush=True)
    return {"command": command, "returncode": result.returncode,
            "log": f"validation/{name}.log",
            "passed_count": int(re.findall(r"(\d+) passed", output)[-1]) if re.search(r"(\d+) passed", output) else None}


baseline = json.loads((ROOT / "baseline_1012_sha256.json").read_text())
original_unchanged = all(hashlib.sha256((ORIGINAL / path).read_bytes()).hexdigest() == digest
                         for path, digest in baseline.items())
if not original_unchanged:
    raise SystemExit("Original source no longer matches the saved baseline")

checks = {
    "backend_regressions": run("backend_regressions", [sys.executable, "-m", "pytest", "-q",
        "tests/test_1012_evidence.py", "tests/test_retrieval_accuracy_regressions.py", "tests/test_chunk_coverage.py", "tests/test_1013_scope.py"], ROOT),
    "frontend_regressions": run("frontend_regressions", ["npm", "run", "test", "--",
        "src/components/__tests__/EvidenceAudit.spec.js"], ROOT / "frontend"),
    "frontend_build": run("frontend_build", ["npm", "run", "build"], ROOT / "frontend"),
    "source_import": run("source_import", [str(ROOT / "start_1013_demo.command"), "--check"], ROOT),
}

from schema_to_workforce.rag.evidence_context import EvidenceContext, EVIDENCE_VERSION
from schema_to_workforce.utils.treaty_structure import read_outline
from schema_to_workforce.utils.pdf_parser import PDFParser
from schema_to_workforce.rag.chunker import ChunkingStrategy, DocumentChunker

coverage_examples = []
for number in range(1, 7):
    pdf = ROOT.parent / f"测试/{number}.pdf"
    parser = PDFParser()
    documents = parser.parse(pdf)
    chunker = DocumentChunker(strategy=ChunkingStrategy.HIERARCHICAL, chunk_size=700, chunk_overlap=120)
    chunks = chunker.chunk_document(documents)
    coverage_examples.append({"pdf": f"{number}.pdf", "strategy": "hierarchical",
        "chunk_size": 700, "chunk_overlap": 120,
        **chunker.coverage_reports[str(pdf.resolve())]})
(OUTPUT / "multi_pdf_chunk_coverage.json").write_text(json.dumps(coverage_examples, ensure_ascii=False, indent=2) + "\n")

old_run = json.loads((ROOT.parent / "测试/pdf4_hierarchical_700_120_deepseek_frontend_settings_20260807_115406/13_2_1_6.json").read_text())
old_chunks = old_run["stages"]["retriever"]["output"]["results"]
ctx4 = EvidenceContext()
expanded = ctx4.expand(old_chunks, old_run["decompose"]["question"], old_run["decompose"]["explanation"])
outline5 = read_outline(ROOT.parent / "测试/5.pdf")
article71 = next(s for s in outline5 if s.kind == "ARTICLE" and s.number == "71")
ctx5 = EvidenceContext()
expanded5 = ctx5.expand([{"id": "pdf5-article71", "content": article71.text, "metadata": article71.metadata}],
                      "Is electronic commerce reconciled with intellectual property?")
ctx3 = EvidenceContext([str(ROOT.parent / "测试/3.pdf")])
examples = {
    "notice": "Actual PDF retrieval/context output; no LLM coding is claimed by this report.",
    "pdf4_2_1_6": {"old_retrieved_article167": any("ARTICLE 167" in c["content"] for c in old_chunks),
        "new_context_retrieved_article167": any(c["metadata"].get("article_heading") == "ARTICLE 167" for c in expanded),
        "candidates": expanded, "context": ctx4.report()},
    "pdf5_1_3_5": {"candidates": expanded5, "context": ctx5.report()},
    "pdf3_2_2_3": {"query": "location of computing facilities use or locate condition for conducting business",
        "candidates": ctx3.search("location of computing facilities use or locate condition for conducting business")},
}
(OUTPUT / "source_context_examples.json").write_text(json.dumps(examples, indent=2, ensure_ascii=False) + "\n")

paths = [p for folder in ("src", "frontend/src", "tests", "scripts") for p in (ROOT / folder).rglob("*")
         if p.is_file() and p.suffix in (".py", ".vue", ".js") and "__pycache__" not in p.parts]
paths += [ROOT / "frontend/index.html", ROOT / "start_1013_demo.command"]
changes = []
patches = []
for path in sorted(paths):
    relative = str(path.relative_to(ROOT))
    old_path = ORIGINAL / relative
    old = old_path.read_text() if old_path.exists() else ""
    new = path.read_text()
    if old == new:
        continue
    changes.append({"path": relative, "status": "modified" if old_path.exists() else "added",
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    patches.extend(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                      fromfile="baseline/" + relative, tofile="1013/" + relative))
(OUTPUT / "source_changes.patch").write_text("".join(patches))
summary = {"generated_at": datetime.now(timezone.utc).isoformat(), "evidence_version": EVIDENCE_VERSION,
           "source_root": str(ROOT), "original_source_unchanged": original_unchanged,
           "codebook_modified": False, "real_llm_calls": 0,
           "model_validation": "Offline simulated model responses exercise the actual pipeline; no live coding accuracy claim.",
           "checks": checks, "changed_files": changes,
           "source_examples": "validation/source_context_examples.json"}
(OUTPUT / "report.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
raise SystemExit(0 if all(c["returncode"] == 0 for c in checks.values()) else 1)

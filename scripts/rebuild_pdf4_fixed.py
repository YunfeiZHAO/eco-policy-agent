"""Create an independent corrected 4.pdf index; preserve earlier databases."""
from pathlib import Path
import contextlib
import hashlib
import json
import os
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "src"))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["ANONYMIZED_TELEMETRY"] = "false"
output = ROOT / "validation"
output.mkdir(exist_ok=True)
with (output / "rebuild_pdf4.log").open("w") as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
    from schema_to_workforce.backend import deps
    from schema_to_workforce.rag.database_manager import DatabaseManager
    from schema_to_workforce.utils.pdf_parser import PDFParser
    manager = DatabaseManager(str(ROOT / "data/databases"))
    deps.db_manager = manager
    name = "4_1012修正版_700_120"
    cfg = next((x for x in manager.list_databases() if x.name == name), None)
    if cfg is None:
        cfg = manager.create_database(name=name, embedding_model="all-MiniLM-L6-v2",
            chunking_strategy="hierarchical", chunk_size=700, chunk_overlap=120,
            use_enhanced=True, description="修复父章节合并漏文；原文337个Article均保留；1095 chunks。")
    source = ROOT.parent / "测试/4.pdf"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    persistent = ROOT / "data/uploads" / f"4_original_{digest[:12]}.pdf"
    persistent.parent.mkdir(exist_ok=True)
    if not persistent.exists():
        shutil.copy2(source, persistent)
    assert hashlib.sha256(persistent.read_bytes()).hexdigest() == digest
    pipeline = deps.get_or_create_pipeline(cfg.db_id)
    stats = pipeline.index_documents([persistent]) if pipeline.vector_store.count() == 0 else {"existing_index": True}
    actual = pipeline.vector_store.get_all_documents()
    parsed = PDFParser().parse(persistent)
    expected_articles = {d.metadata["article_heading"] for d in parsed if d.metadata.get("article_heading")}
    retained_articles = {c["metadata"]["article_heading"] for c in actual if c.get("metadata", {}).get("article_heading")}
    assert retained_articles == expected_articles, sorted(expected_articles - retained_articles)
    assert len(actual) == 1095, len(actual)
    report = {"database_id": cfg.db_id, "database_name": name, "chunk_count": len(actual),
        "parsed_articles": len(expected_articles), "retained_articles": len(retained_articles),
        "missing_articles": sorted(expected_articles - retained_articles), "source_sha256": digest,
        "persistent_source": str(persistent), "index_stats": stats,
        "url": f"http://127.0.0.1:5112/database/{cfg.db_id}"}
    (output / "pdf4_corrected_index.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
print(json.dumps(report, ensure_ascii=False))

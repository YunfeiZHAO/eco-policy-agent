# Getting Started with Metadata Optimization Experiment

## What This Does

This experiment tests **4 different metadata extraction strategies** on your RAG pipeline and automatically ranks them by performance. It uses MLflow to track everything and generates detailed reports.

## Before You Start (2 minutes)

### 1. Validate Your Setup
```bash
uv run python experiments/validate_setup.py
```

This checks that you have:
- ✓ MLflow installed
- ✓ Required dependencies
- ✓ Ground truth data
- ✓ PDFs ready

### 2. What You Need
- PDFs in `data/raw/` directory
- Ground truth at `experiments/gt.jsonl` (already provided)
- 5-15 minutes to run the experiment

## Run It (3 commands)

### Step 1: Start MLflow Dashboard (Optional but Recommended)
```bash
uv run mlflow ui --port 5000 &
```
This opens a dashboard at http://localhost:5000 where you can watch progress.

### Step 2: Run the Experiment
```bash
uv run python experiments/metadata_optimization.py --pdf-dir data/raw
```

This will:
1. Test 4 metadata strategies
2. Index PDFs with each strategy
3. Evaluate retrieval quality
4. Log results to MLflow
5. Save artifacts and metrics

### Step 3: View Results
```bash
uv run python experiments/analyze_metadata_results.py --report
```

You'll see a ranking like:
```
STRATEGY RANKING (by Hit Rate)
─────────────────────────────────────────────────────────────
1. hybrid        | HR: 0.8540 | MRR: 0.7234 | Latency: 45.32ms
2. full          | HR: 0.8420 | MRR: 0.7156 | Latency: 52.18ms
3. standard      | HR: 0.7890 | MRR: 0.6845 | Latency: 38.94ms
4. minimal       | HR: 0.7120 | MRR: 0.6234 | Latency: 31.45ms
```

## Understanding the Results

### Key Metrics

| Metric | Meaning | Good Value |
|--------|---------|-----------|
| **Hit Rate (HR)** | % of queries that find the right document | 0.8+ (80%+) |
| **MRR** | How high the right document ranks | 0.7+ (within top 1-2) |
| **Latency** | Query time in milliseconds | <50ms |

### Strategies Explained

| Strategy | Section Titles | Pages | Structure | Speed | Quality |
|----------|---|---|---|---|---|
| **minimal** | No | No | No | ⚡⚡⚡ | ⭐⭐ |
| **standard** | Yes | Yes | No | ⚡⚡ | ⭐⭐⭐ |
| **full** | Yes | Yes | Yes | ⚡ | ⭐⭐⭐⭐ |
| **hybrid** | Yes | Yes | Yes | ⚡⚡ | ⭐⭐⭐⭐ |

## Export Results

### To CSV (for Excel)
```bash
uv run python experiments/analyze_metadata_results.py --output results.csv
```

### To JSON (for programmatic use)
```bash
uv run python experiments/analyze_metadata_results.py --json analysis.json
```

### Both Report and Exports
```bash
uv run python experiments/analyze_metadata_results.py --report --output results.csv --json analysis.json
```

## Advanced Usage

### Test Only Specific Strategies
```bash
# Test just minimal and standard
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --metadata-strategies minimal standard

# Test just the full strategy
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --metadata-strategies full
```

### Use Remote MLflow Server
```bash
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --mlflow-uri http://your-server:5000
```

### Specify Ground Truth Location
```bash
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --gt-path path/to/your/gt.jsonl
```

## What Gets Saved

### MLflow Artifacts
- Detailed experiment metadata
- Pipeline statistics per strategy
- All parameters and metrics

### Exports (If Requested)
- **CSV**: `results.csv` - Table format for Excel
- **JSON**: `analysis.json` - Full analysis with statistics

### MLflow UI
- View at: http://localhost:5000
- Compare runs side-by-side
- Download raw data

## Next Steps After Experiment

### 1. Identify Best Strategy
Look for:
- Highest hit rate
- Reasonable latency
- Good MRR score

### 2. Integrate into Your Pipeline
```python
from schema_to_workforce.rag.pipeline import RAGPipeline

# Use the best strategy you found
pipeline = RAGPipeline(
    embedding_model="all-MiniLM-L6-v2",
    chunking_strategy=ChunkingStrategy.HIERARCHICAL,
    chunk_size=512,
    hybrid_alpha=0.5,
)

# Metadata extraction happens automatically
pipeline.index_documents(pdf_paths)
```

### 3. (Optional) Run Full Hyperparameter Sweep
Once you know the best metadata strategy, test other hyperparameters:
```bash
uv run python experiments/run_experiments.py --pdf-dir data/raw
```

## Troubleshooting

### "No PDFs found"
Make sure PDFs are in `data/raw/`:
```bash
ls data/raw/*.pdf
```

### "Experiment not found"
- Check that the experiment finished
- Look in `./mlruns/` directory
- Try: `uv run mlflow ui --port 5000` to view local runs

### "Out of memory"
- Test fewer strategies: `--metadata-strategies minimal standard`
- Use smaller PDF set
- Run on a machine with more RAM

### "Very slow indexing"
- The `full` strategy extracts document structure (slower)
- Try `standard` first for quick testing
- Full indexing time depends on PDF size and count

### "No improvement over minimal"
- You might have very simple documents
- Check ground truth relevance chunks are accurate
- Ensure PDFs have proper structure (sections, titles)

## Files You're Using

| File | Purpose |
|------|---------|
| `metadata_optimization.py` | Main experiment runner |
| `analyze_metadata_results.py` | Analysis tool |
| `evaluator.py` | Evaluation metrics |
| `gt.jsonl` | Ground truth data |
| `validate_setup.py` | Validation script |

## Experiment Timeline

- **Minimal setup**: 2 minutes (run validation)
- **Experiment run**: 5-15 minutes (depends on PDF size)
- **Analysis**: 1 minute (generate reports)
- **Total**: ~20 minutes for full cycle

## Quick Command Reference

```bash
# Validate setup
uv run python experiments/validate_setup.py

# Start MLflow UI
uv run mlflow ui --port 5000 &

# Run all strategies
uv run python experiments/metadata_optimization.py --pdf-dir data/raw

# Run specific strategies
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --metadata-strategies minimal standard full

# View report
uv run python experiments/analyze_metadata_results.py --report

# Export results
uv run python experiments/analyze_metadata_results.py --output results.csv
uv run python experiments/analyze_metadata_results.py --json analysis.json

# Combine analysis commands
uv run python experiments/analyze_metadata_results.py \
    --report \
    --output results.csv \
    --json analysis.json
```

## Documentation

- **This file**: Quick start guide
- `QUICK_START.md`: Fast reference
- `README_METADATA_EXPERIMENT.md`: Complete documentation
- `EXPERIMENT_SUMMARY.md`: Overview
- `INDEX.md`: Directory guide

## Ready to Start?

```bash
# 1. Validate
uv run python experiments/validate_setup.py

# 2. Run
uv run python experiments/metadata_optimization.py --pdf-dir data/raw

# 3. Analyze
uv run python experiments/analyze_metadata_results.py --report
```

That's it! The experiment will automatically test all strategies, track results in MLflow, and help you find the best metadata configuration for your RAG pipeline.

---

**Questions?** Check the documentation files or run validation to debug issues.

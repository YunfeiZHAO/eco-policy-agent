# Metadata Optimization Experiment - Summary

## Overview

I've created a comprehensive metadata optimization experiment framework for your RAG pipeline. This experiment systematically tests different metadata extraction strategies to find the optimal configuration for retrieving policy documents.

## What's Been Created

### Core Experiment Files

1. **`metadata_optimization.py`** - Main experiment runner
   - Tests 4 predefined metadata strategies: `minimal`, `standard`, `full`, `hybrid`
   - Integrates with MLflow for experiment tracking
   - Logs metrics, parameters, and artifacts
   - Caches indexed pipelines to avoid redundant work

2. **`analyze_metadata_results.py`** - Results analysis tool
   - Loads MLflow runs and generates insights
   - Prints formatted reports with strategy rankings
   - Exports results to CSV for spreadsheet analysis
   - Exports analysis to JSON for programmatic use

3. **Documentation**
   - `README_METADATA_EXPERIMENT.md` - Comprehensive guide
   - `QUICK_START.md` - Fast reference with common commands
   - `EXPERIMENT_SUMMARY.md` - This file

### Supporting Infrastructure

- **`run_metadata_experiment.sh`** - Bash script to run with MLflow UI
- Integration with existing `evaluator.py` and ground truth data (`gt.jsonl`)

## Metadata Strategies Tested

| Strategy | Section Titles | Page Numbers | Structure | Hierarchy | Best For |
|----------|---|---|---|---|---|
| **minimal** | ✗ | ✗ | ✗ | ✗ | Speed, baseline |
| **standard** | ✓ | ✓ | ✗ | ✗ | Balanced performance |
| **full** | ✓ | ✓ | ✓ | ✓ | Best quality |
| **hybrid** | ✓ | ✓ | ✓ | ✓* | Quality + efficiency |

## Quick Start

### Run the Experiment

```bash
# Start MLflow UI (optional but recommended)
uv run mlflow ui --port 5000 &

# Run experiment with all strategies
uv run python experiments/metadata_optimization.py --pdf-dir data/raw

# Run specific strategies
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --metadata-strategies minimal standard full
```

### Analyze Results

```bash
# Print formatted report
uv run python experiments/analyze_metadata_results.py --report

# Export to CSV
uv run python experiments/analyze_metadata_results.py --output results.csv

# Export to JSON
uv run python experiments/analyze_metadata_results.py --json analysis.json

# View in MLflow UI
# Open http://localhost:5000
```

## What Gets Tracked in MLflow

For each run, the following is recorded:

### Parameters
- All metadata configuration options
- Core hyperparameters (embedding model, chunk size, etc.)
- PDF count

### Metrics
- **hit_rate**: % of queries finding the gold chunk
- **mrr**: Mean Reciprocal Rank (position of gold chunk)
- **mean_latency_ms**: Average query time
- **p95_latency_ms**: 95th percentile query time
- **num_treaties**: Number of treaties evaluated
- **indexing_time_sec**: Time to index documents
- **evaluation_time_sec**: Time to run evaluation
- **per_treaty metrics**: Individual performance for each document

### Artifacts
- `metadata_experiment_results.json`: Detailed statistics and configuration

## Experiment Results

The analysis tool provides:

1. **Summary Statistics**
   - Mean, std dev, and range for each metric
   - Comparison across strategies

2. **Rankings**
   - Strategies ranked by hit rate
   - Best performers identified for each metric

3. **Export Formats**
   - CSV for Excel/pandas analysis
   - JSON for programmatic use

### Example Output

```
STRATEGY RANKING (by Hit Rate)
─────────────────────────────────────────────────────────────
1. hybrid        | HR: 0.8540 | MRR: 0.7234 | Latency: 45.32ms
2. full          | HR: 0.8420 | MRR: 0.7156 | Latency: 52.18ms
3. standard      | HR: 0.7890 | MRR: 0.6845 | Latency: 38.94ms
4. minimal       | HR: 0.7120 | MRR: 0.6234 | Latency: 31.45ms
```

## Integration with Your Pipeline

Once you identify the best metadata strategy:

1. **Note the configuration** from the analysis
2. **Update PDFParser initialization** if needed
3. **Use with RAGPipeline**:
   ```python
   pipeline = RAGPipeline(
       embedding_model="all-MiniLM-L6-v2",
       chunking_strategy=ChunkingStrategy.HIERARCHICAL,
       chunk_size=512,
       hybrid_alpha=0.5,
   )
   ```

## File Structure

```
experiments/
├── metadata_optimization.py               ← Main experiment
├── analyze_metadata_results.py            ← Analysis tool
├── evaluator.py                          ← Evaluation metrics
├── run_experiments.py                    ← Original hyperparameter sweep
├── gt.jsonl                              ← Ground truth (7 treaties, 100+ Q&A pairs)
├── QUICK_START.md                        ← Fast reference
├── README_METADATA_EXPERIMENT.md         ← Full documentation
└── EXPERIMENT_SUMMARY.md                 ← This file
```

## Ground Truth Data

The experiment uses your existing ground truth:
- **File**: `experiments/gt.jsonl`
- **Content**: 7 digital trade treaties with 100+ Q&A pairs
- **Format**: JSONL with treaty name, questions, and relevance chunks

## Key Features

✓ **Caching**: Indexed pipelines are cached to avoid redundant work
✓ **MLflow Integration**: Full experiment tracking and visualization
✓ **Flexible**: Test any subset of strategies
✓ **Comprehensive Metrics**: Hit rate, MRR, latency, per-treaty breakdowns
✓ **Easy Analysis**: Multiple export formats for further analysis
✓ **Reproducible**: All parameters logged, runs can be compared

## Next Steps

1. **Run the experiment**:
   ```bash
   uv run python experiments/metadata_optimization.py --pdf-dir data/raw
   ```

2. **Analyze results**:
   ```bash
   uv run python experiments/analyze_metadata_results.py --report
   ```

3. **Identify best strategy** and note configuration

4. **Integrate into your pipeline** with the optimal metadata config

5. **(Optional) Run full hyperparameter sweep** using `run_experiments.py` with the best metadata strategy

## Troubleshooting

- **No runs found**: Ensure experiment completed; check `./mlruns/` directory
- **Out of memory**: Test fewer strategies first or use smaller PDFs
- **Slow indexing**: The `full` strategy with document structure extraction is slower; test `standard` first
- **No PDFs found**: Verify `--pdf-dir data/raw` contains PDF files

## Related Files

- **Original hyperparameter sweep**: `run_experiments.py`
- **Evaluation metrics**: `evaluator.py`
- **Ground truth data**: `gt.jsonl`, `gt.csv`, `gt.xlsx`

## Questions?

Refer to:
- `QUICK_START.md` for common commands
- `README_METADATA_EXPERIMENT.md` for detailed documentation
- Code comments in `metadata_optimization.py` for implementation details

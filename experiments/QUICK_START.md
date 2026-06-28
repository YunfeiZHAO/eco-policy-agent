# Quick Start: Metadata Optimization Experiment

## One-Minute Setup

```bash
# 1. Start MLflow UI (background)
uv run mlflow ui --port 5000 &

# 2. Run experiment (takes 5-15 minutes depending on data size)
uv run python experiments/metadata_optimization.py --pdf-dir data/raw

# 3. View results
uv run python experiments/analyze_metadata_results.py --report
```

## Common Commands

### Run all metadata strategies
```bash
uv run python experiments/metadata_optimization.py --pdf-dir data/raw
```

### Run specific strategies only
```bash
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --metadata-strategies minimal standard full
```

### Analyze and print report
```bash
uv run python experiments/analyze_metadata_results.py --report
```

### Export results to files
```bash
# CSV for spreadsheet analysis
uv run python experiments/analyze_metadata_results.py --output results.csv

# JSON for programmatic analysis
uv run python experiments/analyze_metadata_results.py --json analysis.json
```

### View in MLflow UI
```bash
# Open in browser
http://localhost:5000
```

## What Each Metadata Strategy Does

| Strategy | Section Titles | Page Numbers | Structure | Hierarchy | Best For |
|----------|---|---|---|---|---|
| `minimal` | ✗ | ✗ | ✗ | ✗ | Speed, small index |
| `standard` | ✓ | ✓ | ✗ | ✗ | Balanced performance |
| `full` | ✓ | ✓ | ✓ | ✓ | Best quality |
| `hybrid` | ✓ | ✓ | ✓ | ✓* | Quality without overhead |

## Output Explanation

### Key Metrics
- **Hit Rate**: % of queries where gold chunk is in results (0-1)
- **MRR**: Mean Reciprocal Rank, how high gold chunk ranks (0-1, higher better)
- **Latency**: Query time in milliseconds (lower better)

### Example Output
```
1. hybrid        | HR: 0.8540 | MRR: 0.7234 | Latency: 45.32ms
2. full          | HR: 0.8420 | MRR: 0.7156 | Latency: 52.18ms
3. standard      | HR: 0.7890 | MRR: 0.6845 | Latency: 38.94ms
4. minimal       | HR: 0.7120 | MRR: 0.6234 | Latency: 31.45ms
```

The "hybrid" strategy performs best with highest hit rate.

## Troubleshooting

### "Experiment not found"
- Make sure the experiment has completed
- Check that MLflow is tracking locally: `ls -la ./mlruns/`

### "No PDFs found"
- Provide correct PDF directory: `--pdf-dir data/raw`
- Make sure PDFs exist in the directory

### Slow performance
- Try just one or two strategies: `--metadata-strategies minimal standard`
- Check ground truth has enough queries: `cat experiments/gt.jsonl | wc -l`

## Next Steps

1. **Identify best strategy** from the report
2. **Use it in your pipeline**:
   ```python
   pipeline = RAGPipeline(
       embedding_model="all-MiniLM-L6-v2",
       chunking_strategy=ChunkingStrategy.HIERARCHICAL,
       chunk_size=512,
       hybrid_alpha=0.5,
   )
   ```
3. **Run full hyperparameter sweep** with the best metadata config
4. **Deploy** with optimized settings

## Documentation

See `README_METADATA_EXPERIMENT.md` for detailed documentation.

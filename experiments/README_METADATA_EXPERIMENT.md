# Metadata Optimization Experiment

This experiment systematically evaluates different metadata extraction and indexing strategies to find the optimal configuration for your RAG pipeline.

## Quick Start

### 1. Run the Experiment

```bash
# Start MLflow UI (optional, but recommended for monitoring)
uv run mlflow ui --port 5000

# In another terminal, run the experiment
uv run python experiments/metadata_optimization.py --pdf-dir data/raw
```

### 2. Analyze Results

```bash
# Print summary report
uv run python experiments/analyze_metadata_results.py --report

# Export to CSV for further analysis
uv run python experiments/analyze_metadata_results.py --output results.csv

# Export analysis to JSON
uv run python experiments/analyze_metadata_results.py --json analysis.json

# View results in MLflow UI
# Open http://localhost:5000
```

## Metadata Strategies

The experiment tests four predefined metadata extraction strategies:

### `minimal`
- **Purpose**: Baseline with minimal metadata
- **Configuration**:
  - No section titles
  - No page numbers
  - No document structure
  - Section depth: 0
  - No hierarchy
  - No formatting preservation
- **Use case**: Fastest indexing, smallest index size

### `standard`
- **Purpose**: Common metadata extraction
- **Configuration**:
  - Section titles: ✓
  - Page numbers: ✓
  - Document structure: ✗
  - Section depth: 1
  - No hierarchy
  - No formatting preservation
- **Use case**: Balance between quality and performance

### `full`
- **Purpose**: Maximum metadata extraction
- **Configuration**:
  - Section titles: ✓
  - Page numbers: ✓
  - Document structure: ✓
  - Section depth: 3
  - Hierarchy: ✓
  - Formatting preservation: ✓
- **Use case**: Best quality (potentially slower)

### `hybrid`
- **Purpose**: Balanced metadata extraction
- **Configuration**:
  - Section titles: ✓
  - Page numbers: ✓
  - Document structure: ✓
  - Section depth: 2
  - Hierarchy: ✓
  - No formatting preservation
- **Use case**: Good quality without extreme overhead

## Running Specific Strategies

Test only certain metadata strategies:

```bash
# Test minimal and standard strategies
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --metadata-strategies minimal standard

# Test only the full strategy
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --metadata-strategies full
```

## Using a Remote MLflow Server

```bash
# Point to remote MLflow instance
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --mlflow-uri http://your-mlflow-server:5000
```

## Results and Metrics

### Key Metrics Tracked

- **Hit Rate**: Percentage of queries where the gold chunk appears in top-k results
- **MRR (Mean Reciprocal Rank)**: Average ranking of the gold chunk (1/rank)
- **Mean Latency**: Average query time in milliseconds
- **P95 Latency**: 95th percentile query time
- **Per-Treaty Metrics**: Individual performance for each document

### Output Structure

Each experiment run is tracked in MLflow with:

1. **Parameters**: Metadata configuration and core hyperparameters
2. **Metrics**: Quality and performance metrics
3. **Artifacts**: Detailed statistics and metadata strategy configuration

## Analysis Commands

### Print formatted report with rankings
```bash
uv run python experiments/analyze_metadata_results.py --report
```

### Export results to CSV
```bash
uv run python experiments/analyze_metadata_results.py --output results.csv
```

### Export full analysis to JSON
```bash
uv run python experiments/analyze_metadata_results.py --json analysis.json
```

### Connect to specific MLflow instance
```bash
uv run python experiments/analyze_metadata_results.py \
    --mlflow-uri http://localhost:5000 \
    --report
```

## Understanding the Results

The analysis script provides:

1. **Summary Statistics**: Mean, std dev, and range for hit rate, MRR, and latency
2. **Best Performers**: Top strategy for each metric
3. **Strategy Ranking**: All strategies ranked by hit rate with full metrics
4. **CSV Export**: For further analysis in Excel/pandas

### Interpreting Key Metrics

- **High Hit Rate** (close to 1.0): The strategy retrieves relevant documents
- **High MRR** (close to 1.0): Relevant documents rank high in results
- **Low Latency**: The strategy performs well on query speed
- **Consistency**: Low std dev indicates stable performance across queries

## Integration with Pipeline

Once you identify the best metadata strategy:

1. **Note the configuration** from the analysis results
2. **Update `RAGPipeline` initialization** in your code:

```python
# Use the best strategy found
pipeline = RAGPipeline(
    embedding_model="all-MiniLM-L6-v2",
    chunking_strategy=ChunkingStrategy.HIERARCHICAL,
    chunk_size=512,
    hybrid_alpha=0.5,
    # Metadata extraction happens automatically based on PDFParser config
)
```

3. **Update PDFParser** if needed for custom metadata extraction
4. **Document your choice** in the configuration

## File Structure

```
experiments/
├── metadata_optimization.py           # Main experiment runner
├── analyze_metadata_results.py        # Analysis and reporting
├── evaluator.py                       # Evaluation metrics
├── run_experiments.py                 # Original hyperparameter sweep
├── run_metadata_experiment.sh         # Bash runner (optional)
├── gt.jsonl                          # Ground truth data
└── README_METADATA_EXPERIMENT.md     # This file
```

## Tips for Best Results

1. **Large Ground Truth Set**: More queries = more reliable metrics
2. **Diverse Queries**: Include varied question types
3. **Multiple Runs**: Rerun to check consistency
4. **Monitor MLflow UI**: Watch progress in real-time
5. **Compare Fair**: Keep non-metadata parameters constant

## Troubleshooting

### No runs found in MLflow
```bash
# Check MLflow is tracking locally
ls -la ./mlruns/

# Or specify explicit URI
uv run python experiments/analyze_metadata_results.py --mlflow-uri http://localhost:5000
```

### Out of memory errors
- Reduce `--metadata-strategies` to test fewer strategies at once
- Use smaller PDF documents for initial testing
- Increase system memory or use a remote MLflow server

### Slow indexing
- Metadata extraction with full document structure can be slow
- Test `minimal` or `standard` strategies first
- Consider running on a machine with more cores

## Next Steps

After identifying the best metadata strategy:

1. Run the full hyperparameter sweep with the best metadata config
2. Test different embedding models and chunking strategies
3. Evaluate on unseen test data
4. Deploy with the optimized configuration

See `run_experiments.py` for full hyperparameter sweep experiments.

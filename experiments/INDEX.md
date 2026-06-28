# Experiments Directory - Complete Index

## 📋 Overview

This directory contains experiment runners and analysis tools for optimizing the RAG pipeline. The main focus is **metadata optimization** - finding the best configuration for extracting and indexing document metadata.

## 🚀 Quick Links

- **Just want to run it?** → See [QUICK_START.md](QUICK_START.md)
- **Need details?** → See [README_METADATA_EXPERIMENT.md](README_METADATA_EXPERIMENT.md)
- **Want a summary?** → See [EXPERIMENT_SUMMARY.md](EXPERIMENT_SUMMARY.md)

## 📁 Files Structure

### Main Experiment Files

| File | Purpose | Status |
|------|---------|--------|
| `metadata_optimization.py` | **NEW** - Main metadata optimization experiment runner | ✅ Ready |
| `analyze_metadata_results.py` | **NEW** - Analysis tool for experiment results | ✅ Ready |
| `validate_setup.py` | **NEW** - Validation script to check setup | ✅ Ready |

### Documentation

| File | Purpose |
|------|---------|
| `QUICK_START.md` | **NEW** - Fast reference for common commands |
| `README_METADATA_EXPERIMENT.md` | **NEW** - Comprehensive experiment guide |
| `EXPERIMENT_SUMMARY.md` | **NEW** - Overview and summary |
| `INDEX.md` | This file - Directory guide |

### Existing Files

| File | Purpose | 
|------|---------|
| `run_experiments.py` | Original hyperparameter sweep experiment |
| `evaluator.py` | Evaluation metrics (used by both experiments) |
| `gt.jsonl` | Ground truth data (7 treaties, 100+ Q&A pairs) |
| `gt.csv` | Ground truth in CSV format |
| `gt.xlsx` | Ground truth in Excel format |
| `gt_pretty.json` | Ground truth in formatted JSON |
| `convert_gt_to_jsonl.py` | Convert ground truth between formats |
| `sagemaker_entry.py` | AWS SageMaker integration |

## 🎯 Getting Started

### 1. Validate Your Setup

```bash
uv run python experiments/validate_setup.py
```

This checks:
- Dependencies (mlflow, numpy, langchain)
- Required files exist
- Ground truth is valid
- PDFs available
- Imports work

### 2. Run the Experiment

```bash
# With MLflow UI (recommended)
uv run mlflow ui --port 5000 &
uv run python experiments/metadata_optimization.py --pdf-dir data/raw

# Or without UI
uv run python experiments/metadata_optimization.py --pdf-dir data/raw
```

### 3. Analyze Results

```bash
# View formatted report
uv run python experiments/analyze_metadata_results.py --report

# Export to CSV
uv run python experiments/analyze_metadata_results.py --output results.csv

# Export to JSON
uv run python experiments/analyze_metadata_results.py --json analysis.json
```

## 📊 What Gets Tested

### Metadata Strategies

1. **minimal** - Baseline (no metadata)
2. **standard** - Basic metadata (titles, pages)
3. **full** - Complete metadata (structure, hierarchy)
4. **hybrid** - Balanced approach

### Metrics Tracked

- Hit Rate (% of queries finding gold chunk)
- MRR (Mean Reciprocal Rank)
- Latency (query time)
- Per-treaty performance

### Output

- MLflow experiment tracking
- Formatted analysis reports
- CSV export for spreadsheets
- JSON export for programmatic use

## 🔧 Common Commands

```bash
# Run all strategies
uv run python experiments/metadata_optimization.py --pdf-dir data/raw

# Run specific strategies
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --metadata-strategies minimal standard

# Test with remote MLflow
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --mlflow-uri http://localhost:5000

# Generate reports
uv run python experiments/analyze_metadata_results.py --report
uv run python experiments/analyze_metadata_results.py --output results.csv
uv run python experiments/analyze_metadata_results.py --json analysis.json
```

## 📈 Workflow

```
┌─────────────────────────┐
│ Run Experiment          │ metadata_optimization.py
├─────────────────────────┤
│ Tests metadata strategies
│ Logs to MLflow
│ Saves results
└──────────────┬──────────┘
               │
┌──────────────▼──────────┐
│ Analyze Results         │ analyze_metadata_results.py
├─────────────────────────┤
│ Load MLflow runs
│ Generate statistics
│ Print reports
│ Export to CSV/JSON
└──────────────┬──────────┘
               │
┌──────────────▼──────────┐
│ Best Strategy Found     │
├─────────────────────────┤
│ Integrate into pipeline
│ Deploy configuration
└─────────────────────────┘
```

## 🧪 Testing Different Configurations

### Test All Strategies
```bash
uv run python experiments/metadata_optimization.py --pdf-dir data/raw
```

### Test Specific Strategies
```bash
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --metadata-strategies minimal standard full
```

### Test Only One Strategy
```bash
uv run python experiments/metadata_optimization.py \
    --pdf-dir data/raw \
    --metadata-strategies standard
```

## 📖 Documentation Files

### QUICK_START.md
Fast reference with:
- One-minute setup
- Common commands
- Metric explanations
- Quick troubleshooting

### README_METADATA_EXPERIMENT.md
Comprehensive guide including:
- Detailed strategy descriptions
- Full command reference
- MLflow integration guide
- Understanding results
- Integration steps
- Troubleshooting

### EXPERIMENT_SUMMARY.md
Overview with:
- What was created
- How to run it
- Results explanation
- Next steps
- File structure

## 🔍 Understanding Results

### Example Report Output

```
STRATEGY RANKING (by Hit Rate)
─────────────────────────────────────────────────────────────
1. hybrid        | HR: 0.8540 | MRR: 0.7234 | Latency: 45.32ms
2. full          | HR: 0.8420 | MRR: 0.7156 | Latency: 52.18ms
3. standard      | HR: 0.7890 | MRR: 0.6845 | Latency: 38.94ms
4. minimal       | HR: 0.7120 | MRR: 0.6234 | Latency: 31.45ms
```

- **HR (Hit Rate)**: Higher is better (max 1.0)
- **MRR**: Higher is better (max 1.0)
- **Latency**: Lower is better

## ⚙️ MLflow Integration

### Start MLflow UI
```bash
uv run mlflow ui --port 5000
```

### View Runs
- Open: http://localhost:5000
- See all experiment runs
- Compare metrics
- View parameters and artifacts

### Access Runs Programmatically
```bash
uv run python experiments/analyze_metadata_results.py \
    --mlflow-uri http://localhost:5000 \
    --report
```

## 🚨 Troubleshooting

### Setup Issues
Run validation:
```bash
uv run python experiments/validate_setup.py
```

### No Results
- Ensure experiment completed
- Check `./mlruns/` directory exists
- Verify ground truth at `experiments/gt.jsonl`

### Memory Issues
- Test fewer strategies first
- Use smaller PDF set
- Try `minimal` and `standard` only

### Slow Indexing
- `full` strategy with structure extraction is slowest
- Start with `standard` for quick testing

## 📝 Ground Truth Data

- **Location**: `experiments/gt.jsonl`
- **Format**: JSONL (one treaty per line)
- **Content**: 7 digital trade treaties
- **Questions**: 100+ Q&A pairs with relevance chunks
- **Formats**: Available as JSONL, CSV, XLSX

## 🔗 Integration Path

1. **Run experiment** → Find best metadata strategy
2. **Analyze results** → Confirm best performer
3. **Update RAGPipeline** → Use best configuration
4. **(Optional) Run full sweep** → Test other hyperparameters with best metadata
5. **Deploy** → Use optimized configuration in production

## 📚 Related Files

- **RAG Pipeline**: `src/schema_to_workforce/rag/pipeline.py`
- **Evaluator**: `experiments/evaluator.py`
- **Ground Truth**: `experiments/gt.jsonl`
- **Original Sweep**: `experiments/run_experiments.py`

## 💡 Tips

- MLflow UI is helpful for monitoring long runs
- Export to CSV for analysis in Excel/pandas
- Run validation first to catch setup issues
- Start with fewer strategies for quick testing
- Test with real PDF documents for best results

## 📞 Support

- **Quick help**: See QUICK_START.md
- **Detailed guide**: See README_METADATA_EXPERIMENT.md
- **Overview**: See EXPERIMENT_SUMMARY.md
- **Setup issues**: Run `validate_setup.py`

---

**Created**: Metadata optimization experiment framework
**Status**: Ready to use
**Next**: Run `uv run python experiments/validate_setup.py` to get started

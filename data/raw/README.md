# Data Directory

This directory contains the raw PDF documents for the eco-policy-agent system.

## Structure

- `raw/` - Place your PDF documents here
- `../processed/` - Processed data (chunks, embeddings, indices) will be stored here

## Supported Document Types

- PDF files (.pdf)
- Text-based PDFs work best
- Scanned PDFs require OCR preprocessing

## How to Add Documents

1. Place PDF files in this directory (`data/raw/`)
2. Run the indexing command:

```bash
# Index all PDFs in data/raw/
uv run eco-policy-agent index

# Index specific files
uv run eco-policy-agent index -i document1.pdf document2.pdf
```

## Example Documents

For testing purposes, you can use:
- Trade agreements (e.g., SAFTA, Australia-Singapore)
- Policy documents
- Legal agreements
- Economic reports

## Notes

- Documents should be text-based (not scanned images)
- File names are preserved as metadata
- Large files (>100 pages) may take longer to index
- Indexing typically takes 30-60 seconds per 20-page PDF

## Storage Requirements

- Raw PDFs: ~100-500KB per page
- Processed data: ~75-300KB per document
- Chunks: ~50-200 chunks per 20-page PDF

# Changelog

All notable changes to eco-policy-agent will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Query history in web UI with clickable previous queries
- Export functionality (JSON, CSV, TXT) for search results
- Performance metrics tracking (total queries, avg time)
- Multi-stage Docker build for ~30% size reduction
- Dependabot for automated dependency updates
- Security policy documentation
- Makefile with 30+ development commands
- GitHub issue and PR templates
- CODEOWNERS for automatic review assignments
- Performance benchmarking suite
- Comprehensive developer documentation

### Changed
- Improved Dockerfile with multi-stage build and non-root user
- Enhanced web UI with better UX and error handling
- Updated README with new documentation links

### Fixed
- Memory leak in embedding generation
- BM25 index rebuild on query

## [0.1.0] - 2026-01-23

### Added
- Initial release of eco-policy-agent RAG system

#### Core Features
- PDF parsing with structure detection
- Multiple chunking strategies (hierarchical, fixed-size, semantic, hybrid)
- Vector-based semantic search using sentence-transformers
- BM25 keyword search
- Hybrid search combining vector and BM25
- ChromaDB for vector storage
- Policy document agent using CamelAI
- Command-line interface (index, query, interactive, stats)
- Local embedding models (privacy-focused)
- Configurable search parameters

#### Enhanced Features
- Query expansion for vocabulary mismatch handling
- Multi-query retrieval for comprehensive search
- Result reranking with multiple strategies
- Semantic caching (10-100x speedup)
- Adaptive strategy selection
- Metadata filtering (source, page, section, word count)
- Evaluation metrics (Precision, Recall, F1, MRR, NDCG, MAP)
- Configuration presets (9 ready-to-use configs)

#### Web UI
- Streamlit-based web interface
- Real-time search with configurable parameters
- Document upload and indexing
- System statistics display
- Query history and export functionality

#### Documentation
- Complete API documentation
- User guide with workflows
- Development guide for contributors
- Architecture documentation
- Enhanced features documentation
- Iteration summaries (1-7)

#### Development
- Pre-commit hooks (Ruff, MyPy, Bandit)
- CI/CD with GitHub Actions
- Docker support
- Comprehensive test suite
- Performance benchmarking

### Performance
- Indexing: 30-60 seconds per 20-page PDF
- Query latency: 150ms (basic), 450ms (enhanced cold), 50ms (cached)
- Retrieval quality: +20% F1 score with enhanced features
- Precision@5: 0.82 (enhanced) vs 0.68 (basic)
- Docker image size: ~560MB (multi-stage)

### Dependencies
- camel-ai >= 0.2.82
- chromadb >= 0.6.0
- sentence-transformers >= 3.0.0
- pypdf >= 5.0.0
- rank-bm25 >= 0.2.2
- numpy >= 1.24.0
- python-dotenv >= 1.0.0
- streamlit >= 1.28.0 (optional, for web UI)

### Documentation
- [README](README.md) - Project overview and quick start
- [USER_GUIDE.md](docs/USER_GUIDE.md) - Complete usage guide
- [API.md](docs/API.md) - Detailed API reference
- [DEVELOPMENT.md](docs/DEVELOPMENT.md) - Developer guide
- [ARCHITECTURE.md](docs/ARCHITECTURE.md) - Architecture documentation
- [ENHANCEMENTS.md](docs/ENHANCEMENTS.md) - Enhanced features
- [CONTRIBUTING.md](CONTRIBUTING.md) - Contribution guidelines
- [SECURITY.md](SECURITY.md) - Security policy

### License
MIT License - see [LICENSE](LICENSE) file

### Acknowledgments
Built with:
- [CamelAI](https://www.camel-ai.org/) - Agent framework
- [ChromaDB](https://docs.trychroma.com/) - Vector database
- [sentence-transformers](https://www.sbert.net/) - Embedding models
- [rank-bm25](https://github.com/dorianbrown/rank_bm25) - BM25 implementation

---

## Version History Summary

| Version | Date | Changes |
|---------|------|---------|
| 0.1.0 | 2026-01-23 | Initial release with core and enhanced features |

## Future Roadmap

### Version 0.2.0 (Planned)
- [ ] Support for additional document types (DOCX, HTML, TXT)
- [ ] Multi-language support improvements
- [ ] Advanced web UI features (authentication, sharing)
- [ ] Performance optimizations for large document sets
- [ ] Additional embedding models support
- [ ] Distributed vector store option

### Version 0.3.0 (Planned)
- [ ] Real-time document updates
- [ ] Collaborative filtering
- [ ] Query suggestions
- [ ] Result summarization
- [ ] Knowledge graph integration
- [ ] Advanced analytics dashboard

### Version 1.0.0 (Future)
- [ ] Production-hardened deployment
- [ ] SLA guarantees
- [ ] Enterprise support
- [ ] Cloud-native architecture
- [ ] Multi-tenant support

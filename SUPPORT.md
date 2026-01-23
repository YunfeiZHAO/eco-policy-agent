# Support

## Need Help?

Don't worry, we're here to help! Please check the resources below before creating a support request.

## Quick Links

- 📖 [Documentation](https://github.com/YunfeiZHAO/eco-policy-agent/tree/main/docs)
- 🐛 [Known Issues](https://github.com/YunfeiZHAO/eco-policy-agent/issues)
- 💬 [Discussions](https://github.com/YunfeiZHAO/eco-policy-agent/discussions)
- 📚 [User Guide](https://github.com/YunfeiZHAO/eco-policy-agent/blob/main/docs/USER_GUIDE.md)

## Common Issues

### Installation Problems

**Problem**: Installation fails with dependency errors
- **Solution**: Make sure you're using Python 3.12+
- **Solution**: Try `uv sync` instead of pip
- **Solution**: Check uv is installed: `uv --version`

**Problem**: Import errors when running
- **Solution**: Ensure you've activated the virtual environment
- **Solution**: Run `uv sync` to install all dependencies

### Indexing Problems

**Problem**: "No documents found" error
- **Solution**: Make sure PDFs are in `data/raw/`
- **Solution**: Check file permissions
- **Solution**: Verify PDFs are text-based (not scanned images)

**Problem**: Indexing is very slow
- **Solution**: This is normal for large documents
- **Solution**: Try reducing `chunk_size` parameter
- **Solution**: Use `fixed_size` chunking strategy for faster processing

### Query Problems

**Problem**: No results returned
- **Solution**: Make sure documents are indexed first
- **Solution**: Try different `alpha` values (0.3 for specific terms, 0.7 for concepts)
- **Solution**: Check your query spelling

**Problem**: Results are not relevant
- **Solution**: Try different search method (`--search-method bm25`)
- **Solution**: Use enhanced pipeline with query expansion
- **Solution**: Rephrase your query

### API Key Problems

**Problem**: API key errors
- **Solution**: Set `OPENAI_API_KEY` environment variable
- **Solution**: Verify key is valid and has credits
- **Solution**: Check for extra spaces in key

### Docker Problems

**Problem**: Docker build fails
- **Solution**: Make sure Docker is running
- **Solution**: Try `docker build --no-cache` if build is cached
- **Solution**: Check available disk space

**Problem**: Container has no internet access
- **Solution**: This is expected for local-only mode
- **Solution**: All core features work offline

## Getting Help

### 1. Check Documentation

Most questions can be answered by our documentation:

- **[README](README.md)**: Start here for overview
- **[User Guide](docs/USER_GUIDE.md)**: Detailed usage instructions
- **[API Documentation](docs/API.md)**: API reference
- **[Development Guide](docs/DEVELOPMENT.md)**: For contributors
- **[Troubleshooting](docs/USER_GUIDE.md#troubleshooting)**: Common issues

### 2. Search Existing Issues

Before creating a new issue:

- Check [open issues](https://github.com/YunfeiZHAO/eco-policy-agent/issues)
- Check [closed issues](https://github.com/YunfeiZHAO/eco-policy-agent/issues?q=is%3Aissue+is%3Aclosed)
- Search in [discussions](https://github.com/YunfeiZHAO/eco-policy-agent/discussions)

### 3. Ask in Discussions

For questions, how-to guides, or general discussion:

- Start a new [Discussion](https://github.com/YunfeiZHAO/eco-policy-agent/discussions/new)
- Choose the right category (Question, Show & Tell, Ideas)
- Be descriptive and provide context

### 4. Report a Bug

If you've found a bug:

1. Check it's not already reported
2. Use the [Bug Report template](https://github.com/YunfeiZHAO/eco-policy-agent/issues/new?template=bug_report.md)
3. Include:
   - Steps to reproduce
   - Expected vs actual behavior
   - Environment details (OS, Python version)
   - Error messages and logs

### 5. Request a Feature

For new features or enhancements:

1. Check [feature requests](https://github.com/YunfeiZHAO/eco-policy-agent/issues?q=is%3Aissue+label%3Aenhancement)
2. Use the [Feature Request template](https://github.com/YunfeiZHAO/eco-policy-agent/issues/new?template=feature_request.md)
3. Describe the use case clearly
4. Explain why it would be useful

### 6. Security Issues

For security vulnerabilities:

- **DO NOT** create a public issue
- Email: security@example.com (replace with actual email)
- See [SECURITY.md](SECURITY.md) for details

## Response Time

We aim to respond to all issues within:

- **Bugs**: 7 days
- **Features**: 14 days (for consideration)
- **Questions**: 7 days
- **Security**: Within 48 hours

## Community Guidelines

Please be:
- **Respectful**: Treat everyone with kindness
- **Patient**: Volunteers may take time to respond
- **Clear**: Provide detailed information
- **Constructive**: Focus on what can be improved

## Professional Support

For enterprise support, custom development, or consulting:

- [Contact us](mailto:contact@example.com) (replace with actual email)
- See [SPONSORS.md](SPONSORS.md) for support options

## Other Resources

- [Contributing](CONTRIBUTING.md): How to contribute
- [Code of Conduct](CODE_OF_CONDUCT.md): Community guidelines
- [Security Policy](SECURITY.md): Security procedures

---

We appreciate your interest in eco-policy-agent! 🙏

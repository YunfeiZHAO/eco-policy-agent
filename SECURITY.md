# Security Policy

## Supported Versions

Currently, only the latest version of eco-policy-agent is supported with security updates.

| Version | Supported          |
|---------|--------------------|
| Latest  | :white_check_mark: |

## Reporting a Vulnerability

We take the security of eco-policy-agent seriously. If you discover a security vulnerability, please follow these steps:

### 1. DO NOT create a public issue

Creating a public issue before the vulnerability is patched would expose all users to potential attacks.

### 2. Send us a private email

Email the details to: **security@example.com** (replace with actual security email)

Please include:
- Description of the vulnerability
- Steps to reproduce the issue
- Potential impact if exploited
- Suggested fix (if known)

### 3. What happens next?

1. **Confirmation**: We will confirm receipt of your report within 48 hours
2. **Investigation**: We will investigate the vulnerability
3. **Patch**: We will develop a security patch
4. **Release**: We will release a new version with the fix
5. **Disclosure**: We will publicly disclose the vulnerability after the patch is released

### 4. Timeline

Our target timeline for security issues:
- Initial response: Within 48 hours
- Investigation: Within 7 days
- Patch development: Within 14 days
- Security release: As soon as patch is ready

### 5. Recognition

Security researchers who responsibly disclose vulnerabilities will be:
- Credited in the release notes (if desired)
- Listed in our Security Hall of Fame
- Eligible for eco-policy-agent swag (if available)

## Security Best Practices

### For Users

1. **Keep Updated**: Always use the latest version
2. **API Keys**: Never commit API keys to repositories
3. **Environment Variables**: Use `.env` files for sensitive data
4. **Docker**: Run containers as non-root user
5. **Network**: Only expose necessary ports

### For Developers

1. **Dependencies**: Regularly update dependencies
2. **Code Review**: All code must be reviewed
3. **Testing**: Write tests for security-critical code
4. **Secrets**: Never log sensitive information
5. **Validation**: Validate all user inputs

## Security Features

### Built-in Protections

1. **Local Processing**: All document processing happens locally
2. **No Telemetry**: We don't collect usage data
3. **API Keys**: Keys are only stored locally in environment variables
4. **Input Validation**: All user inputs are validated
5. **Error Messages**: Errors don't expose sensitive information

### Known Security Considerations

1. **LLM API Calls**: Query content is sent to LLM providers (OpenAI/Zhipu)
2. **Embedding Models**: Runs locally with no external API calls
3. **Vector Store**: Local ChromaDB instance (not exposed by default)
4. **Web UI**: Runs locally; no authentication by default

## Recommended Deployment

### Production Checklist

- [ ] Use environment variables for all secrets
- [ ] Enable HTTPS/TLS for web UI
- [ ] Implement authentication for web UI
- [ ] Use Docker non-root user
- [ ] Limit container resources
- [ ] Enable logging and monitoring
- [ ] Regular security updates
- [ ] Network isolation if possible

### Docker Security

```bash
# Run as non-root user (built-in)
docker run --user appuser eco-policy-agent

# Read-only root filesystem
docker run --read-only --tmpfs /tmp eco-policy-agent

# Drop all capabilities
docker run --cap-drop=ALL eco-policy-agent

# Resource limits
docker run --memory="2g" --cpus="2" eco-policy-agent
```

### Web UI Security

If deploying the web UI publicly:

1. **Authentication**: Add authentication middleware
2. **HTTPS**: Enable SSL/TLS
3. **Rate Limiting**: Implement rate limiting
4. **Input Validation**: Validate all user inputs
5. **CORS**: Configure CORS properly
6. **Session Management**: Secure session handling

## Dependency Security

We use automated tools to monitor dependencies:

- **Dependabot**: Automated dependency updates
- **GitHub Actions**: Security scanning on every PR
- **Bandit**: Python security linter
- **Safety**: Security vulnerability scanner

### Updating Dependencies

```bash
# Check for updates
uv pip list --outdated

# Update dependencies
uv sync --upgrade

# Run security scan
uv run safety check
uv run bandit -r src/
```

## Vulnerability Disclosure

### Past Vulnerabilities

*(To be updated if/when vulnerabilities are discovered and patched)*

### Security Changelog

Version 0.1.0 (2026-01-23):
- Initial release
- No known vulnerabilities

## Security Audits

*(To be updated when external security audits are performed)*

## Contact

For security questions or concerns:
- **Email**: security@example.com (replace with actual email)
- **GitHub Security Advisories**: https://github.com/YunfeiZHAO/eco-policy-agent/security/advisories
- **PGP Key**: *(Add PGP key if available)*

## Resources

- [GitHub Security Best Practices](https://docs.github.com/en/code-security)
- [OWASP Python Security](https://cheatsheetseries.owasp.org/cheatsheets/Python_Security_Cheat_Sheet.html)
- [Python Security Documentation](https://docs.python.org/3/security/index.html)

---

Thank you for helping keep eco-policy-agent secure! 🛡️

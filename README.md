# DCA 1207version

DCA is a workflow for coding policy documents with source evidence and multiple Judge agents. This version provides an English interface and translates fixed program diagnostics when they are displayed.

The workflow retains the 1201 behavior: Judges provide coding opinions, reasoning, citations, and specific uncertainties; Result owns the final code and reasoning; post-review checks provide a separate review status. The 1207 changes leave workflow logic, model prompts, retrieval, coding, and review rules unchanged. Source quotations, free-form model responses, saved records, and exports retain their original content.

## Setup

Use Python 3.12 or newer and Node.js/npm. From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
npm --prefix frontend ci
cp .env.example .env
```

Set at least one model provider API key in your local `.env`.

## Start version 1207

On macOS, double-click **打开1207测试.command**, or run:

```bash
./start_1207_demo.command
```

The launchers use the repository's `.venv`. Set `POLICY_DEMO_PYTHON` to use an existing Python environment. Keep the startup terminal open while using the application.

- Frontend: <http://127.0.0.1:5207/>
- Backend health: <http://127.0.0.1:8207/health>, reporting `demo_version: "1207"`.

Create a database in the interface and import your own documents. Local API keys, databases, run histories, research PDFs, dependency installations, and caches are excluded from this source release.

See [README_1207.txt](README_1207.txt) for the UI change scope, [README_1201.txt](README_1201.txt) for Judge opinion handling, and [README_1129.txt](README_1129.txt) for Result/post-review and 0/null behavior. Older launchers and reports are retained as version history; use the 1207 launcher above.

## Validation

```bash
./start_1207_demo.command --check
npm --prefix frontend test -- --reporter=dot
npm --prefix frontend run build
```

The local 1207 snapshot passed 67 frontend tests across six test files, the production build, and six browser scenarios. Checks verify that English diagnostics do not mutate saved decisions, source quotations, or original model records. The browser check uses intercepted test data and makes no live model calls. Reports and screenshots are in `validation_1207/`.

The unchanged 1201 backend previously passed 83 targeted tests covering Judge opinions, Result/post-review behavior, input isolation, and compact inputs. This is not a claim that the complete historical backend test suite was run.

`VERSION_1207_MANIFEST.json` records the local version snapshot. GitHub packaging additionally provides this setup guide, a portable launcher environment path, and verification summaries with machine-local paths omitted; `validation_1207/github_upload_20261208.json` records those differences.

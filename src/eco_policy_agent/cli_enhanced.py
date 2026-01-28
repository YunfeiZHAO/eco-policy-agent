"""
Enhanced CLI for eco-policy-agent with rich output and more commands.

Features:
- Rich terminal output with colors and formatting
- Progress bars for long operations
- Interactive prompts
- Admin commands
- Debug tools
- Shell completion
"""

# mypy: disable-error-code="union-attr"

import time
from pathlib import Path

import click

# Try to import rich for enhanced output
try:
    from rich import print as rprint
    from rich.console import Console
    from rich.json import JSON
    from rich.panel import Panel
    from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
    from rich.table import Table
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False
    # Fallback to standard print
    Console = type('Console', (), {})  # type: ignore[misc, assignment]
    rprint = print  # type: ignore[assignment]

import contextlib

from eco_policy_agent.config import get_config
from eco_policy_agent.monitoring import (
    create_health_checker,
    get_prometheus_metrics,
)
from eco_policy_agent.monitoring.health import HealthStatus
from eco_policy_agent.rag.pipeline import RAGPipeline


def get_console() -> Console | None:
    """Get console instance (rich or standard)."""
    if RICH_AVAILABLE:
        return Console()
    return None


# ============================================================================
# CLI Commands
# ============================================================================

@click.group()
@click.version_option(version="1.0.0")
def cli() -> None:
    """Eco-Policy-Agent - RAG system for policy documents."""
    pass


@cli.command()
@click.argument("files", nargs=-1, type=click.Path(exists=True))
@click.option("--force", "-f", is_flag=True, help="Force reindex")
@click.option("--chunk-size", default=512, type=int, help="Chunk size")
@click.option("--chunk-overlap", default=50, type=int, help="Chunk overlap")
@click.option("--strategy", default="hierarchical", type=click.Choice(["hierarchical", "fixed_size", "semantic"]), help="Chunking strategy")
def index(files, force, chunk_size, chunk_overlap, strategy) -> None:
    """Index PDF documents into the RAG system."""
    console = get_console()

    if console:
        console.print(Panel.fit("[bold cyan]Indexing Documents[/bold cyan]"))
    else:
        print("Indexing Documents")
        print("-" * 40)

    config = get_config()

    # Get files
    if not files:
        raw_dir = Path("data/raw")
        if not raw_dir.exists():
            console.print("[red]Error: data/raw directory not found[/red]")
            return
        files = list(raw_dir.glob("*.pdf")) + list(raw_dir.glob("*.txt"))

    if not files:
        console.print("[yellow]No files found to index[/yellow]")
        return

    console.print(f"Found {len(files)} files")
    console.print(f"Chunk size: {chunk_size}, Overlap: {chunk_overlap}")
    console.print(f"Strategy: {strategy}")

    # Initialize pipeline
    console.print("\n[bold]Initializing pipeline...[/bold]")

    pipeline = RAGPipeline(
        vector_db_path=config.vector_store.path,
        collection_name=config.vector_store.collection_name,
        chunking_strategy=strategy,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    # Index with progress
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        console=console,
        transient=False,
    ) as progress:
        task = progress.add_task("Indexing documents...", total=len(files))

        for file_path in files:
            progress.update(task, description=f"Indexing {Path(file_path).name}")
            time.sleep(0.1)  # Simulate progress

    # Actually index
    stats = pipeline.index_documents(list(files), force_reindex=force)

    # Display results
    if console:
        table = Table(title="Indexing Results", show_header=True, header_style="bold magenta")
        table.add_column("Metric", style="cyan")
        table.add_column("Value", justify="right", style="green")

        table.add_row("Total Documents", str(stats['total_docs']))
        table.add_row("Parsed", str(stats['parsed']))
        table.add_row("Chunks Created", str(stats['chunked']))
        table.add_row("Embeddings Generated", str(stats['embedded']))

        console.print("\n")
        console.print(table)

        if stats['errors']:
            console.print(f"\n[yellow]Errors: {len(stats['errors'])}[/yellow]")
            for error in stats['errors'][:3]:
                console.print(f"  [red]✗[/red] {error}")
    else:
        print(f"\n{'='*50}")
        print("Indexing Results")
        print(f"{'='*50}")
        print(f"Total Documents: {stats['total_docs']}")
        print(f"Successfully Parsed: {stats['parsed']}")
        print(f"Chunks Created: {stats['chunked']}")
        print(f"Embeddings: {stats['embedded']}")

    console.print("\n[green]✓[/green] Indexing complete!")


@cli.command()
@click.argument("query")
@click.option("--top-k", "-k", default=5, type=int, help="Number of results")
@click.option("--method", default="hybrid", type=click.Choice(["hybrid", "vector", "keyword"]), help="Search method")
@click.option("--json", is_flag=True, help="Output as JSON")
@click.option("--explain", is_flag=True, help="Show explanation")
def query(query, top_k, method, json, explain) -> None:
    """Query the RAG system."""
    console = get_console()

    config = get_config()

    console.print(f"Query: [cyan]{query}[/cyan]")
    console.print(f"Method: {method}, Top-K: {top_k}")

    # Initialize pipeline
    pipeline = RAGPipeline(
        vector_db_path=config.vector_store.path,
        collection_name=config.vector_store.collection_name,
    )

    # Execute query
    start = time.time()
    results = pipeline.query(query, top_k=top_k, method=method)
    duration = time.time() - start

    console.print(f"\n[bold]Found {len(results)} results in {duration:.3f}s[/bold]")

    if json:
        # Output as JSON
        import json
        console.print(JSON(json.dumps(results, indent=2), indent=2))
    else:
        # Display results
        for i, result in enumerate(results, 1):
            score = result.get('score', 0)
            content = result.get('content', '')[:150]
            metadata = result.get('metadata', {})
            source = metadata.get('source', 'Unknown')

            if console:
                console.print(f"\n[bold cyan]Result {i}[/bold cyan] [yellow](score: {score:.3f})[/yellow]")
                console.print(f"Source: [dim]{source}[/dim]")
                console.print(f"Content: {content}...")
            else:
                print(f"\nResult {i} (score: {score:.3f})")
                print(f"Source: {source}")
                print(f"Content: {content}...")


@cli.command()
def status() -> None:
    """Show system status and statistics."""
    console = get_console()

    config = get_config()
    create_health_checker()
    get_prometheus_metrics()

    console.print(Panel.fit("[bold cyan]System Status[/bold cyan]"))

    # Get pipeline stats
    pipeline = RAGPipeline(
        vector_db_path=config.vector_store.path,
        collection_name=config.vector_store.collection_name,
    )
    stats = pipeline.get_stats()

    # Display stats
    if console:
        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Component", style="cyan")
        table.add_column("Status", style="green")
        table.add_column("Details", style="dim")

        table.add_row("Vector Store", config.vector_store.path, f"{stats['chunks_indexed']} chunks")
        table.add_row("Collection", config.vector_store.collection_name, "OK")
        table.add_row("Embedding Model", config.vector_store.embedding_model, f"{stats['chunks_indexed']} chunks")

        console.print(table)
    else:
        print("\nSystem Status")
        print("-" * 40)
        print(f"Vector Store: {config.vector_store.path}")
        print(f"Collection: {config.vector_store.collection_name}")
        print(f"Chunks Indexed: {stats['chunks_indexed']}")


@cli.command()
def health() -> None:
    """Run health checks on all components."""
    console = get_console()

    config = get_config()
    health_checker = create_health_checker()

    console.print(Panel.fit("[bold cyan]Health Check[/bold cyan]"))

    # Create components dict
    pipeline = RAGPipeline(
        vector_db_path=config.vector_store.path,
        collection_name=config.vector_store.collection_name,
    )

    components = {
        "vector_store": pipeline.vector_store,
        "cache": None,  # Will be added if using enhanced pipeline
        "embedding_model": pipeline.embedding_model,
    }

    # Run health checks
    health = health_checker.run_all_checks(components)

    # Display results
    if console:
        for check in health.checks:
            status_color = {
                HealthStatus.HEALTHY: "green",
                HealthStatus.DEGRADED: "yellow",
                HealthStatus.UNHEALTHY: "red",
                HealthStatus.UNKNOWN: "dim",
            }.get(check.status, "white")

            symbol = {
                HealthStatus.HEALTHY: "✓",
                HealthStatus.DEGRADED: "⚠",
                HealthStatus.UNHEALTHY: "✗",
                HealthStatus.UNKNOWN: "?",
            }.get(check.status, "?")

            console.print(f"[{status_color}]{symbol}[/ {status_color}] {check.name}: {check.message}")
            console.print(f"   Duration: {check.duration_ms:.1f}ms", style="dim")

        console.print(f"\n[bold]Overall Status:[/bold] {health.status.value}")
        console.print(f"Uptime: {health.uptime_seconds:.1f}s")
        console.print(f"Checks: {health.passed_checks}/{health.total_checks} passed")

    else:
        print(f"\nOverall Status: {health.status.value}")
        print(f"Uptime: {health.uptime_seconds:.1f}s")
        print(f"Checks: {health.passed_checks}/{health.total_checks} passed")


@cli.command()
@click.option("--format", type=click.Choice(["json", "prometheus"]), default="json")
def metrics(format) -> None:
    """Export metrics in specified format."""
    console = get_console()

    prometheus_metrics = get_prometheus_metrics()

    if format == "prometheus":
        # Export Prometheus format
        metrics_data = prometheus_metrics.export_metrics()

        if console:
            import io

            output = io.BytesIO(metrics_data)
            console.print(output.read().decode('utf-8'))
        else:
            print(metrics_data.decode('utf-8'))
    else:
        # Export JSON format
        metrics_dict = prometheus_metrics.get_metrics_dict()

        if console:
            console.print(JSON(metrics_dict, indent=2))  # type: ignore[arg-type]
        else:
            import json
            print(json.dumps(metrics_dict, indent=2))


@cli.command()
@click.argument("directory", type=click.Path(), default=".")
@click.option("--recursive", "-r", is_flag=True, help="Recursive analysis")
def analyze(directory, recursive) -> None:
    """Analyze codebase statistics."""
    console = get_console()

    console.print(Panel.fit("[bold cyan]Code Analysis[/bold cyan]"))
    console.print(f"Analyzing: {directory}")
    console.print(f"Recursive: {recursive}")

    # Count files and lines
    from pathlib import Path

    path = Path(directory)
    py_files = list(path.rglob("*.py")) if recursive else list(path.glob("*.py"))

    total_lines = 0
    total_files = len(py_files)

    for file in py_files:
        with contextlib.suppress(OSError, UnicodeDecodeError):
            total_lines += len(file.read_text(encoding='utf-8', errors='ignore').splitlines())

    # Display results
    if console:
        table = Table(title="Code Statistics", show_header=True)
        table.add_column("Metric", style="cyan")
        table.add_column("Value", justify="right", style="green")

        table.add_row("Python Files", str(total_files))
        table.add_row("Total Lines", str(total_lines))

        if total_files > 0:
            table.add_row("Avg Lines/File", str(total_lines // total_files))

        console.print(table)
    else:
        print(f"Python Files: {total_files}")
        print(f"Total Lines: {total_lines}")


@cli.command()
@click.option("--path", type=click.Path(), default="data/chroma_db", help="Path to clean")
def clean(path) -> None:
    """Clean cache and temporary files."""
    console = get_console()

    console.print(Panel.fit("[bold red]Cleanup[/bold red]"))
    console.print(f"Path: {path}")

    if not click.confirm("\nDo you want to continue?"):
        console.print("[yellow]Cancelled[/yellow]")
        return

    # Clean
    import shutil
    from pathlib import Path

    path_obj = Path(path)

    if path_obj.exists():
        shutil.rmtree(path_obj)
        console.print(f"[green]✓[/green] Removed: {path}")
    else:
        console.print(f"[yellow]Path does not exist: {path}[/yellow]")

    # Clean cache
    cache_dir = Path("data/query_cache")
    if cache_dir.exists():
        shutil.rmtree(cache_dir)
        console.print(f"[green]✓[/green] Removed: {cache_dir}")


@cli.command()
@click.option("--port", default=8000, type=int, help="Port number")
@click.option("--host", default="0.0.0.0", help="Host address")
@click.option("--reload", is_flag=True, help="Auto-reload on changes")
def serve(port, host, reload) -> None:
    """Start the API server."""
    console = get_console()

    import uvicorn

    console.print(Panel.fit("[bold cyan]Starting API Server[/bold cyan]"))
    console.print(f"Host: {host}")
    console.print(f"Port: {port}")
    console.print(f"Reload: {reload}")

    console.print("\n[green]✓[/green] Server running at:")
    console.print(f"   http://{host}:{port}")
    console.print(f"   http://{host}:{port}/docs")
    console.print(f"   http://{host}:{port}/metrics")
    console.print("\n[yellow]Press Ctrl+C to stop[/yellow]")

    uvicorn.run(
        "eco_policy_agent.api.app:app",
        host=host,
        port=port,
        reload=reload,
    )


@cli.command()
@click.option("--port", default=8501, type=int, help="Port number")
@click.option("--host", default="0.0.0.0", help="Host address")
def webui(port, host) -> None:
    """Start the web UI."""
    console = get_console()

    console.print(Panel.fit("[bold cyan]Starting Web UI[/bold cyan]"))
    console.print(f"Host: {host}")
    console.print(f"Port: {port}")

    console.print("\n[green]✓[/green] WebUI running at:")
    console.print(f"   http://{host}:{port}")
    console.print("\n[yellow]Press Ctrl+C to stop[/yellow]")

    import subprocess
    subprocess.run([
        "streamlit", "run",
        "src/eco_policy_agent/web_app.py",
        "--server.port", str(port),
        "--server.address", host,
    ])


@cli.command()
def config() -> None:
    """Show current configuration."""
    console = get_console()

    cfg = get_config()

    if console:
        # Display configuration
        table = Table(title="Configuration", show_header=True)
        table.add_column("Section", style="cyan")
        table.add_column("Setting", style="dim")
        table.add_column("Value", style="green")

        # Vector Store
        table.add_row("Vector Store", "Path", cfg.vector_store.path)
        table.add_row("Vector Store", "Collection", cfg.vector_store.collection_name)
        table.add_row("Vector Store", "Model", cfg.vector_store.embedding_model)

        # Chunking
        table.add_row("Chunking", "Strategy", cfg.chunking.strategy)
        table.add_row("Chunking", "Size", str(cfg.chunking.chunk_size))
        table.add_row("Chunking", "Overlap", str(cfg.chunking.chunk_overlap))

        # Search
        table.add_row("Search", "Top-K", str(cfg.search.default_top_k))
        table.add_row("Search", "Method", cfg.search.default_method)
        table.add_row("Search", "Alpha", str(cfg.search.hybrid_alpha))

        # Cache
        table.add_row("Cache", "Enabled", str(cfg.cache.enabled))
        table.add_row("Cache", "TTL", f"{cfg.cache.ttl_hours}h")
        table.add_row("Cache", "Max Size", str(cfg.cache.max_size))

        console.print(table)
    else:
        print("\nConfiguration:")
        print("-" * 40)
        print(f"Vector Store Path: {cfg.vector_store.path}")
        print(f"Collection: {cfg.vector_store.collection_name}")
        print(f"Embedding Model: {cfg.vector_store.embedding_model}")
        print(f"Chunking Strategy: {cfg.chunking.strategy}")
        print(f"Chunk Size: {cfg.chunking.chunk_size}")
        print(f"Cache Enabled: {cfg.cache.enabled}")


# ============================================================================
# Admin Commands
# ============================================================================

@cli.group()
def admin() -> None:
    """Administrative commands."""
    pass


@admin.command()
def reset() -> None:
    """Reset all data (requires confirmation)."""
    console = get_console()

    console.print(Panel.fit("[bold red]System Reset[/bold red]"))
    console.print("[red]WARNING: This will delete all indexed data![/red]")

    if not click.confirm("\nAre you absolutely sure?"):
        console.print("[yellow]Cancelled[/yellow]")
        return

    if not click.confirm("This is your last chance to cancel! Continue?"):
        console.print("[yellow]Cancelled[/yellow]")
        return

    # Perform reset
    import shutil
    from pathlib import Path

    paths_to_remove = [
        "data/chroma_db",
        "data/query_cache",
    ]

    for path_str in paths_to_remove:
        path = Path(path_str)
        if path.exists():
            shutil.rmtree(path)
            console.print(f"[green]✓[/green] Removed: {path}")

    console.print("\n[green]✓[/green] System reset complete!")


@admin.command()
@click.option("--output", "-o", type=click.Path(), help="Output file")
def backup(output) -> None:
    """Backup all data."""
    console = get_console()

    if not output:
        output = f"backups/backup_{time.strftime('%Y%m%d_%H%M%S')}"

    console.print(Panel.fit("[bold cyan]Creating Backup[/bold cyan]"))
    console.print(f"Output: {output}")

    import shutil
    from pathlib import Path

    output_path = Path(output)
    output_path.mkdir(parents=True, exist_ok=True)

    # Backup data
    data_dir = Path("data")
    if data_dir.exists():
        for item in data_dir.iterdir():
            dest = output_path / item.name
            if item.is_dir():
                shutil.copytree(item, dest)
            else:
                shutil.copy2(item, dest)
            console.print(f"[green]✓[/green] Backed up: {item.name}")

    console.print(f"\n[green]✓[/green] Backup complete: {output}")


@admin.command()
@click.argument("backup_path", type=click.Path(exists=True))
def restore(backup_path) -> None:
    """Restore from backup."""
    console = get_console()

    console.print(Panel.fit("[bold yellow]Restoring from Backup[/bold yellow]"))
    console.print(f"Source: {backup_path}")

    if not click.confirm("\nThis will overwrite existing data. Continue?"):
        console.print("[yellow]Cancelled[/yellow]")
        return

    import shutil
    from pathlib import Path

    # Restore data
    data_dir = Path("data")
    backup_data = backup_path / "data"

    if backup_data.exists():
        for item in backup_data.iterdir():
            dest = data_dir / item.name
            if dest.exists():
                if dest.is_dir():
                    shutil.rmtree(dest)
                else:
                    dest.unlink()

            if item.is_dir():
                shutil.copytree(item, dest)
            else:
                shutil.copy2(item, dest)

            console.print(f"[green]✓[/green] Restored: {item.name}")

    console.print("\n[green]✓[/green] Restore complete!")


# ============================================================================
# Debug Commands
# ============================================================================

@cli.group()
def debug() -> None:
    """Debugging and troubleshooting tools."""
    pass


@debug.command()
def test_query() -> None:
    """Test a simple query interactively."""
    console = get_console()

    console.print(Panel.fit("[bold cyan]Query Debugger[/bold cyan]"))

    query = click.prompt("Enter your query", type=str)
    top_k = click.prompt("Top-K results", default=5, type=int)

    config = get_config()
    pipeline = RAGPipeline(
        vector_db_path=config.vector_store.path,
        collection_name=config.vector_store.collection_name,
    )

    console.print("\n[bold]Executing query...[/bold]")

    start = time.time()
    results = pipeline.query(query, top_k=top_k)
    duration = time.time() - start

    console.print(f"[bold]Results:[/bold] {len(results)} in {duration:.3f}s")

    for i, result in enumerate(results, 1):
        score = result.get('score', 0)
        content = result.get('content', '')[:200]

        console.print(f"\n[bold cyan]{i}.[/bold cyan] [yellow]Score: {score:.3f}[/yellow]")
        console.print(content)


@debug.command()
def test_embedding() -> None:
    """Test embedding generation."""
    console = get_console()

    console.print(Panel.fit("[bold cyan]Embedding Test[/bold cyan]"))

    text = click.prompt("Enter text to embed", type=str)

    config = get_config()
    from eco_policy_agent.rag.embeddings import EmbeddingModel

    model = EmbeddingModel(model_name=config.vector_store.embedding_model)

    console.print("\n[bold]Generating embedding...[/bold]")

    start = time.time()
    embedding = model.embed_query(text)  # type: ignore[attr-defined]
    duration = time.time() - start

    console.print(f"[green]✓[/green] Generated in {duration:.3f}s")
    console.print(f"Dimension: {len(embedding)}")
    console.print(f"First 5 values: {embedding[:5]}")


@debug.command()
def test_cache() -> None:
    """Test cache functionality."""
    console = get_console()

    console.print(Panel.fit("[bold cyan]Cache Test[/bold cyan]"))

    from eco_policy_agent.rag.cache import ResultCache

    cache = ResultCache()

    # Test write
    console.print("\n[bold]Testing cache write...[/bold]")
    test_data = [{"id": "1", "content": "Test"}]
    cache.set("test_query", test_data)
    console.print("[green]✓[/green] Write successful")

    # Test read
    console.print("\n[bold]Testing cache read...[/bold]")
    result = cache.get("test_query")
    console.print(f"[green]✓[/green] Read successful: {len(result or [])} items")

    # Show stats
    stats = cache.get_stats()
    console.print("\n[bold]Cache Stats:[/bold]")
    console.print(f"  Hits: {stats['hits']}")
    console.print(f"  Misses: {stats['misses']}")
    console.print(f"  Hit Rate: {stats['hit_rate']:.1%}")


def main() -> None:
    """Entry point for CLI."""
    cli()


if __name__ == "__main__":
    main()

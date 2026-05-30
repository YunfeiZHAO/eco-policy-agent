"""
Database manager for handling multiple RAG databases.

Each database has its own:
- Vector store (ChromaDB)
- BM25 index
- Metadata and hyperparameters
- Query history with annotations
"""

import json
import shutil
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Any
import uuid


@dataclass
class DatabaseConfig:
    """Configuration for a single database."""
    name: str
    db_id: str
    created_at: str
    embedding_model: str
    chunking_strategy: str
    chunk_size: int
    chunk_overlap: int
    use_enhanced: bool
    description: str = ""
    default_model: str | None = None  # Per-database default LLM model

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DatabaseConfig":
        # Handle backward compatibility - default_model may not exist in old configs
        if "default_model" not in data:
            data["default_model"] = None
        return cls(**data)


@dataclass
class QueryRecord:
    """A single query record in history."""
    query_id: str
    query: str
    timestamp: str
    num_results: int
    query_time: float
    score_threshold: float
    results: list[dict[str, Any]]
    annotations: dict[str, bool]  # result_id -> is_good
    llm_response: str | None = None  # LLM-generated answer
    model_name: str | None = None  # Model used for LLM response
    model_endpoint: str | None = None  # Endpoint used (e.g., "xiaomimimo.com")
    feedback_rating: int | None = None  # 1–5 user star rating
    feedback_comment: str | None = None  # optional free-text comment
    source: str | None = None  # "workflow" | "ask" | "workforce"
    conversation_id: str | None = None  # groups messages in same chat session
    workflow_output: dict | None = None  # full workflow JSON for re-show
    workflow_name: str | None = None  # user-supplied name for saved workflow
    validation_rating: int | None = None  # human reviewer 1–5 rating (step 6)
    validation_comment: str | None = None  # human reviewer comment

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "QueryRecord":
        # Handle backward compatibility
        if "model_name" not in data:
            data["model_name"] = None
        if "model_endpoint" not in data:
            data["model_endpoint"] = None
        if "feedback_rating" not in data:
            data["feedback_rating"] = None
        if "feedback_comment" not in data:
            data["feedback_comment"] = None
        if "source" not in data:
            data["source"] = None
        if "conversation_id" not in data:
            data["conversation_id"] = None
        if "workflow_output" not in data:
            data["workflow_output"] = None
        if "workflow_name" not in data:
            data["workflow_name"] = None
        if "validation_rating" not in data:
            data["validation_rating"] = None
        if "validation_comment" not in data:
            data["validation_comment"] = None
        return cls(**data)


class DatabaseManager:
    """
    Manager for multiple RAG databases.

    Databases are stored in: data/databases/{db_name}/
    - config.json: Database configuration
    - chroma_db/: Vector store
    - bm25_index.pkl: BM25 index
    - query_history.json: Query history with annotations
    """

    def __init__(self, base_path: str = "data/databases"):
        """
        Initialize the database manager.

        Args:
            base_path: Base directory for all databases
        """
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)
        self.registry_path = self.base_path / "registry.json"
        self.registry: dict[str, DatabaseConfig] = {}
        self._load_registry()

    def _load_registry(self) -> None:
        """Load the database registry from disk."""
        if self.registry_path.exists():
            with open(self.registry_path, "r") as f:
                data = json.load(f)
                self.registry = {
                    db_id: DatabaseConfig.from_dict(config_data)
                    for db_id, config_data in data.items()
                }
        else:
            self.registry = {}

    def _save_registry(self) -> None:
        """Save the database registry to disk."""
        data = {
            db_id: config.to_dict()
            for db_id, config in self.registry.items()
        }
        with open(self.registry_path, "w") as f:
            json.dump(data, f, indent=2)

    def list_databases(self) -> list[DatabaseConfig]:
        """List all available databases."""
        return list(self.registry.values())

    def get_database(self, db_id: str) -> DatabaseConfig | None:
        """Get a database configuration by ID."""
        return self.registry.get(db_id)

    def update_database(self, db_id: str, **kwargs) -> DatabaseConfig | None:
        """Update database configuration.

        Args:
            db_id: Database ID to update
            **kwargs: Fields to update (e.g., default_model="mimo-v2.5")

        Returns:
            Updated config or None if not found
        """
        if db_id not in self.registry:
            return None

        config = self.registry[db_id]
        for key, value in kwargs.items():
            if hasattr(config, key):
                setattr(config, key, value)

        # Save to disk
        db_path = self.base_path / db_id
        config_path = db_path / "config.json"
        with open(config_path, "w") as f:
            json.dump(config.to_dict(), f, indent=2)

        self._save_registry()
        return config

    def database_exists(self, db_id: str) -> bool:
        """Check if a database exists."""
        return db_id in self.registry

    def create_database(
        self,
        name: str,
        embedding_model: str = "all-MiniLM-L6-v2",
        chunking_strategy: str = "hierarchical",
        chunk_size: int = 512,
        chunk_overlap: int = 50,
        use_enhanced: bool = True,
        description: str = "",
    ) -> DatabaseConfig:
        """
        Create a new database.

        Args:
            name: Display name for the database
            embedding_model: Embedding model name
            chunking_strategy: Chunking strategy
            chunk_size: Chunk size in tokens
            chunk_overlap: Chunk overlap in tokens
            use_enhanced: Whether to use enhanced features
            description: Optional description

        Returns:
            The created database configuration

        Raises:
            ValueError: If database name already exists
        """
        # Generate unique ID
        db_id = str(uuid.uuid4())[:8]

        # Create configuration
        config = DatabaseConfig(
            name=name,
            db_id=db_id,
            created_at=datetime.now().isoformat(),
            embedding_model=embedding_model,
            chunking_strategy=chunking_strategy,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            use_enhanced=use_enhanced,
            description=description,
        )

        # Create database directory
        db_path = self.base_path / db_id
        db_path.mkdir(parents=True, exist_ok=True)

        # Create subdirectories
        (db_path / "chroma_db").mkdir(exist_ok=True)
        (db_path / "bm25_index").mkdir(exist_ok=True)

        # Save config
        config_path = db_path / "config.json"
        with open(config_path, "w") as f:
            json.dump(config.to_dict(), f, indent=2)

        # Create empty query history
        history_path = db_path / "query_history.json"
        with open(history_path, "w") as f:
            json.dump([], f, indent=2)

        # Add to registry
        self.registry[db_id] = config
        self._save_registry()

        return config

    def delete_database(self, db_id: str) -> bool:
        """
        Delete a database.

        Args:
            db_id: Database ID to delete

        Returns:
            True if deleted, False if not found
        """
        if db_id not in self.registry:
            return False

        # Remove directory
        db_path = self.base_path / db_id
        if db_path.exists():
            shutil.rmtree(db_path)

        # Remove from registry
        del self.registry[db_id]
        self._save_registry()

        return True

    def get_database_path(self, db_id: str) -> Path | None:
        """Get the filesystem path for a database."""
        if db_id not in self.registry:
            return None
        return self.base_path / db_id

    def save_query_record(self, db_id: str, record: QueryRecord) -> bool:
        """
        Save a query record to the database history.

        Args:
            db_id: Database ID
            record: Query record to save

        Returns:
            True if saved, False if database not found
        """
        if db_id not in self.registry:
            return False

        db_path = self.base_path / db_id
        history_path = db_path / "query_history.json"

        # Load existing history
        if history_path.exists():
            with open(history_path, "r") as f:
                history = json.load(f)
        else:
            history = []

        # Add new record
        history.append(record.to_dict())

        # Save (keep last 1000 queries)
        history = history[-1000:]
        with open(history_path, "w") as f:
            json.dump(history, f, indent=2)

        return True

    def get_query_history(self, db_id: str) -> list[QueryRecord]:
        """
        Get query history for a database.

        Args:
            db_id: Database ID

        Returns:
            List of query records
        """
        if db_id not in self.registry:
            return []

        db_path = self.base_path / db_id
        history_path = db_path / "query_history.json"

        if not history_path.exists():
            return []

        with open(history_path, "r") as f:
            history = json.load(f)

        return [QueryRecord.from_dict(record) for record in history]

    def update_annotation(
        self,
        db_id: str,
        query_id: str,
        result_id: str,
        is_good: bool | None,
    ) -> bool:
        """
        Update annotation for a query result.

        Args:
            db_id: Database ID
            query_id: Query record ID
            result_id: Result chunk ID
            is_good: True for good, False for not good, None to remove annotation

        Returns:
            True if updated, False if not found
        """
        if db_id not in self.registry:
            return False

        db_path = self.base_path / db_id
        history_path = db_path / "query_history.json"

        if not history_path.exists():
            return False

        with open(history_path, "r") as f:
            history = json.load(f)

        # Find and update the query record
        for record in history:
            if record.get("query_id") == query_id:
                annotations = record.get("annotations", {})
                if is_good is None:
                    annotations.pop(result_id, None)
                else:
                    annotations[result_id] = is_good
                record["annotations"] = annotations

                # Save updated history
                with open(history_path, "w") as f:
                    json.dump(history, f, indent=2)
                return True

        return False

    def update_feedback(
        self,
        db_id: str,
        query_id: str,
        rating: int,
        comment: str | None,
    ) -> bool:
        """Save user feedback (1–5 star rating and optional comment) for a query."""
        if db_id not in self.registry:
            return False

        db_path = self.base_path / db_id
        history_path = db_path / "query_history.json"

        if not history_path.exists():
            return False

        with open(history_path, "r", encoding="utf-8") as f:
            history = json.load(f)

        for record in history:
            if record.get("query_id") == query_id:
                record["feedback_rating"] = rating
                record["feedback_comment"] = comment
                with open(history_path, "w", encoding="utf-8") as f:
                    json.dump(history, f, indent=2)
                return True

        return False

    def update_workflow_name(
        self,
        db_id: str,
        query_id: str,
        name: str,
    ) -> bool:
        """Set a user-supplied name on an existing workflow record."""
        if db_id not in self.registry:
            return False

        db_path = self.base_path / db_id
        history_path = db_path / "query_history.json"

        if not history_path.exists():
            return False

        with open(history_path, "r", encoding="utf-8") as f:
            history = json.load(f)

        for record in history:
            if record.get("query_id") == query_id:
                record["workflow_name"] = name
                with open(history_path, "w", encoding="utf-8") as f:
                    json.dump(history, f, indent=2)
                return True

        return False

    def update_validation(
        self,
        db_id: str,
        query_id: str,
        rating: int,
        comment: str | None,
    ) -> bool:
        """Save human reviewer validation (1–5 rating and optional comment) for a workflow record."""
        if db_id not in self.registry:
            return False

        db_path = self.base_path / db_id
        history_path = db_path / "query_history.json"

        if not history_path.exists():
            return False

        with open(history_path, "r", encoding="utf-8") as f:
            history = json.load(f)

        for record in history:
            if record.get("query_id") == query_id:
                record["validation_rating"] = rating
                record["validation_comment"] = comment
                with open(history_path, "w", encoding="utf-8") as f:
                    json.dump(history, f, indent=2)
                return True

        return False

    def import_query_records(
        self,
        db_id: str,
        records: list[dict[str, Any]],
    ) -> dict[str, int]:
        """
        Merge imported records into the database history, deduplicating by query_id.

        Returns a dict with 'added' and 'skipped' counts.
        """
        if db_id not in self.registry:
            return {"added": 0, "skipped": 0}

        db_path = self.base_path / db_id
        history_path = db_path / "query_history.json"

        if history_path.exists():
            with open(history_path, "r", encoding="utf-8") as f:
                history = json.load(f)
        else:
            history = []

        existing_ids = {r.get("query_id") for r in history}
        added = 0
        skipped = 0
        for record in records:
            qid = record.get("query_id")
            if qid and qid in existing_ids:
                skipped += 1
            else:
                history.append(record)
                if qid:
                    existing_ids.add(qid)
                added += 1

        history = history[-1000:]
        with open(history_path, "w", encoding="utf-8") as f:
            json.dump(history, f, indent=2)

        return {"added": added, "skipped": skipped}

    def update_llm_response(
        self,
        db_id: str,
        query_id: str,
        llm_response: str,
    ) -> bool:
        """
        Update or add LLM response to a query record.

        Args:
            db_id: Database ID
            query_id: Query record ID
            llm_response: LLM-generated answer

        Returns:
            True if updated, False if not found
        """
        if db_id not in self.registry:
            return False

        db_path = self.base_path / db_id
        history_path = db_path / "query_history.json"

        if not history_path.exists():
            return False

        with open(history_path, "r") as f:
            history = json.load(f)

        # Find and update the query record
        for record in history:
            if record.get("query_id") == query_id:
                record["llm_response"] = llm_response

                # Save updated history
                with open(history_path, "w") as f:
                    json.dump(history, f, indent=2)
                return True

        return False

    def get_database_stats(self, db_id: str) -> dict[str, Any] | None:
        """
        Get statistics for a database.

        Args:
            db_id: Database ID

        Returns:
            dictionary with statistics or None if not found
        """
        if db_id not in self.registry:
            return None

        config = self.registry[db_id]
        db_path = self.base_path / db_id

        # Count query records
        history_path = db_path / "query_history.json"
        query_count = 0
        if history_path.exists():
            with open(history_path, "r") as f:
                history = json.load(f)
                query_count = len(history)

        # Check if index exists
        chroma_path = db_path / "chroma_db"
        has_index = chroma_path.exists() and any(chroma_path.iterdir())

        return {
            "db_id": db_id,
            "name": config.name,
            "created_at": config.created_at,
            "query_count": query_count,
            "has_index": has_index,
            "config": config.to_dict(),
        }

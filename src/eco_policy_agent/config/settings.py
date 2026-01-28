"""
Unified configuration management for eco-policy-agent.

This module provides centralized configuration management with support for:
- Environment variables
- Configuration files (YAML/TOML)
- Default values
- Validation
- Type conversion
"""

import os
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, TypeVar

import yaml

T = TypeVar('T', bound='BaseConfig')


class ConfigurationError(Exception):
    """Raised when configuration is invalid."""
    pass


def _get_env_or_default(
    env_var: str,
    default: Any,
    cast_type: type | Callable[[Any], Any] | None = None,
) -> Any:
    """
    Get value from environment variable or return default.

    Args:
        env_var: Environment variable name
        default: Default value if env var not set
        cast_type: Optional type or callable to cast value to

    Returns:
        Value from environment or default
    """
    value = os.environ.get(env_var)

    if value is None:
        return default

    if cast_type is not None:
        try:
            return cast_type(value)
        except (ValueError, TypeError) as e:
            raise ConfigurationError(
                f"Invalid value for {env_var}: {value}. "
                f"Cannot cast to {cast_type.__name__ if hasattr(cast_type, '__name__') else str(cast_type)}"
            ) from e

    return value


def _load_yaml_config(config_path: Path) -> dict[str, Any]:
    """
    Load configuration from YAML file.

    Args:
        config_path: Path to YAML config file

    Returns:
        Configuration dictionary
    """
    if not config_path.exists():
        return {}

    try:
        with open(config_path) as f:
            return yaml.safe_load(f) or {}
    except yaml.YAMLError as e:
        raise ConfigurationError(
            f"Failed to parse config file {config_path}: {e}"
        ) from e


@dataclass
class VectorStoreConfig:
    """Configuration for vector store."""

    path: str = field(
        default_factory=lambda: _get_env_or_default(
            "VECTOR_DB_PATH",
            "data/chroma_db"
        )
    )
    collection_name: str = field(
        default_factory=lambda: _get_env_or_default(
            "COLLECTION_NAME",
            "policy_documents"
        )
    )
    embedding_model: str = field(
        default_factory=lambda: _get_env_or_default(
            "EMBEDDING_MODEL",
            "all-MiniLM-L6-v2"
        )
    )
    persist_directory: str = field(
        default_factory=lambda: _get_env_or_default(
            "PERSIST_DIRECTORY",
            "data/chroma_db"
        )
    )


@dataclass
class ChunkingConfig:
    """Configuration for document chunking."""

    strategy: str = field(
        default_factory=lambda: _get_env_or_default(
            "CHUNKING_STRATEGY",
            "hierarchical"
        )
    )
    chunk_size: int = field(
        default_factory=lambda: _get_env_or_default(
            "CHUNK_SIZE",
            512,
            cast_type=int
        )
    )
    chunk_overlap: int = field(
        default_factory=lambda: _get_env_or_default(
            "CHUNK_OVERLAP",
            50,
            cast_type=int
        )
    )


@dataclass
class SearchConfig:
    """Configuration for search."""

    default_top_k: int = field(
        default_factory=lambda: _get_env_or_default(
            "DEFAULT_TOP_K",
            5,
            cast_type=int
        )
    )
    default_method: str = field(
        default_factory=lambda: _get_env_or_default(
            "DEFAULT_SEARCH_METHOD",
            "hybrid"
        )
    )
    hybrid_alpha: float = field(
        default_factory=lambda: _get_env_or_default(
            "HYBRID_ALPHA",
            0.5,
            cast_type=float
        )
    )
    max_top_k: int = field(
        default_factory=lambda: _get_env_or_default(
            "MAX_TOP_K",
            100,
            cast_type=int
        )
    )


@dataclass
class CacheConfig:
    """Configuration for caching."""

    enabled: bool = field(
        default_factory=lambda: _get_env_or_default(
            "CACHE_ENABLED",
            True,
            cast_type=lambda x: x.lower() in ('true', '1', 'yes')
        )
    )
    cache_dir: str = field(
        default_factory=lambda: _get_env_or_default(
            "CACHE_DIR",
            "data/query_cache"
        )
    )
    ttl_hours: int = field(
        default_factory=lambda: _get_env_or_default(
            "CACHE_TTL_HOURS",
            24,
            cast_type=int
        )
    )
    max_size: int = field(
        default_factory=lambda: _get_env_or_default(
            "CACHE_MAX_SIZE",
            1000,
            cast_type=int
        )
    )
    use_semantic: bool = field(
        default_factory=lambda: _get_env_or_default(
            "CACHE_SEMANTIC",
            False,
            cast_type=lambda x: x.lower() in ('true', '1', 'yes')
        )
    )
    similarity_threshold: float = field(
        default_factory=lambda: _get_env_or_default(
            "CACHE_SIMILARITY_THRESHOLD",
            0.85,
            cast_type=float
        )
    )


@dataclass
class APIConfig:
    """Configuration for API server."""

    host: str = field(
        default_factory=lambda: _get_env_or_default(
            "API_HOST",
            "0.0.0.0"
        )
    )
    port: int = field(
        default_factory=lambda: _get_env_or_default(
            "API_PORT",
            8000,
            cast_type=int
        )
    )
    workers: int = field(
        default_factory=lambda: _get_env_or_default(
            "API_WORKERS",
            1,
            cast_type=int
        )
    )
    reload: bool = field(
        default_factory=lambda: _get_env_or_default(
            "API_RELOAD",
            False,
            cast_type=lambda x: x.lower() in ('true', '1', 'yes')
        )
    )
    log_level: str = field(
        default_factory=lambda: _get_env_or_default(
            "API_LOG_LEVEL",
            "INFO"
        )
    )
    cors_origins: list = field(
        default_factory=lambda: _get_env_or_default(
            "CORS_ORIGINS",
            "*"
        ).split(",")
    )


@dataclass
class WebUIConfig:
    """Configuration for web UI."""

    host: str = field(
        default_factory=lambda: _get_env_or_default(
            "WEBUI_HOST",
            "0.0.0.0"
        )
    )
    port: int = field(
        default_factory=lambda: _get_env_or_default(
            "WEBUI_PORT",
            8501,
            cast_type=int
        )
    )
    title: str = field(
        default_factory=lambda: _get_env_or_default(
            "WEBUI_TITLE",
            "Eco-Policy-Agent"
        )
    )


@dataclass
class MonitoringConfig:
    """Configuration for monitoring."""

    enabled: bool = field(
        default_factory=lambda: _get_env_or_default(
            "MONITORING_ENABLED",
            True,
            cast_type=lambda x: x.lower() in ('true', '1', 'yes')
        )
    )
    metrics_port: int = field(
        default_factory=lambda: _get_env_or_default(
            "METRICS_PORT",
            9090,
            cast_type=int
        )
    )
    log_level: str = field(
        default_factory=lambda: _get_env_or_default(
            "LOG_LEVEL",
            "INFO"
        )
    )


@dataclass
class LLMConfig:
    """Configuration for LLM integration."""

    provider: str = field(
        default_factory=lambda: _get_env_or_default(
            "LLM_PROVIDER",
            "openai"
        )
    )
    api_key: str = field(
        default_factory=lambda: _get_env_or_default(
            "LLM_API_KEY",
            ""
        )
    )
    model: str = field(
        default_factory=lambda: _get_env_or_default(
            "LLM_MODEL",
            "gpt-3.5-turbo"
        )
    )
    temperature: float = field(
        default_factory=lambda: _get_env_or_default(
            "LLM_TEMPERATURE",
            0.7,
            cast_type=float
        )
    )
    max_tokens: int = field(
        default_factory=lambda: _get_env_or_default(
            "LLM_MAX_TOKENS",
            1000,
            cast_type=int
        )
    )


@dataclass
class SecurityConfig:
    """Configuration for security."""

    max_query_length: int = field(
        default_factory=lambda: _get_env_or_default(
            "MAX_QUERY_LENGTH",
            10000,
            cast_type=int
        )
    )
    enable_validation: bool = field(
        default_factory=lambda: _get_env_or_default(
            "ENABLE_VALIDATION",
            True,
            cast_type=lambda x: x.lower() in ('true', '1', 'yes')
        )
    )
    allowed_extensions: list = field(
        default_factory=lambda: [
            ".pdf", ".txt", ".md", ".docx", ".doc"
        ]
    )


@dataclass
class BaseConfig:
    """Base configuration class."""

    vector_store: VectorStoreConfig = field(default_factory=VectorStoreConfig)
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)
    search: SearchConfig = field(default_factory=SearchConfig)
    cache: CacheConfig = field(default_factory=CacheConfig)
    api: APIConfig = field(default_factory=APIConfig)
    webui: WebUIConfig = field(default_factory=WebUIConfig)
    monitoring: MonitoringConfig = field(default_factory=MonitoringConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)

    @classmethod
    def from_yaml(cls: type[T], config_path: Path) -> T:
        """
        Load configuration from YAML file.

        Args:
            config_path: Path to YAML config file

        Returns:
            Configuration instance
        """
        yaml_config = _load_yaml_config(config_path)

        # Create instances of nested configs
        vector_store = VectorStoreConfig(**yaml_config.get('vector_store', {}))
        chunking = ChunkingConfig(**yaml_config.get('chunking', {}))
        search = SearchConfig(**yaml_config.get('search', {}))
        cache = CacheConfig(**yaml_config.get('cache', {}))
        api = APIConfig(**yaml_config.get('api', {}))
        webui = WebUIConfig(**yaml_config.get('webui', {}))
        monitoring = MonitoringConfig(**yaml_config.get('monitoring', {}))
        llm = LLMConfig(**yaml_config.get('llm', {}))
        security = SecurityConfig(**yaml_config.get('security', {}))

        return cls(
            vector_store=vector_store,
            chunking=chunking,
            search=search,
            cache=cache,
            api=api,
            webui=webui,
            monitoring=monitoring,
            llm=llm,
            security=security,
        )

    def to_yaml(self, yaml_path: Path) -> None:
        """
        Save configuration to YAML file.

        Args:
            yaml_path: Path to save YAML config
        """
        yaml_path.parent.mkdir(parents=True, exist_ok=True)

        config_dict = {
            'vector_store': asdict(self.vector_store),
            'chunking': asdict(self.chunking),
            'search': asdict(self.search),
            'cache': asdict(self.cache),
            'api': asdict(self.api),
            'webui': asdict(self.webui),
            'monitoring': asdict(self.monitoring),
            'llm': asdict(self.llm),
            'security': asdict(self.security),
        }

        with open(yaml_path, 'w') as f:
            yaml.dump(config_dict, f, default_flow_style=False)

    def validate(self) -> None:
        """
        Validate configuration.

        Raises:
            ConfigurationError: If configuration is invalid
        """
        # Validate chunking
        if self.chunking.chunk_size < 50:
            raise ConfigurationError(
                f"chunk_size must be at least 50, got {self.chunking.chunk_size}"
            )

        if self.chunking.chunk_overlap >= self.chunking.chunk_size:
            raise ConfigurationError(
                "chunk_overlap must be less than chunk_size"
            )

        # Validate search
        if not (1 <= self.search.default_top_k <= self.search.max_top_k):
            raise ConfigurationError(
                "default_top_k must be between 1 and max_top_k"
            )

        if not (0.0 <= self.search.hybrid_alpha <= 1.0):
            raise ConfigurationError(
                "hybrid_alpha must be between 0 and 1"
            )

        # Validate cache
        if self.cache.ttl_hours <= 0:
            raise ConfigurationError(
                "cache_ttl_hours must be positive"
            )

        if self.cache.max_size <= 0:
            raise ConfigurationError(
                "cache_max_size must be positive"
            )

        # Validate API
        if not (1024 <= self.api.port <= 65535):
            raise ConfigurationError(
                "api_port must be between 1024 and 65535"
            )

        # Validate WebUI
        if not (1024 <= self.webui.port <= 65535):
            raise ConfigurationError(
                "webui_port must be between 1024 and 65535"
            )

        # Validate monitoring
        if not (1024 <= self.monitoring.metrics_port <= 65535):
            raise ConfigurationError(
                "metrics_port must be between 1024 and 65535"
            )


# Global configuration instance
_config: BaseConfig | None = None


def get_config(config_path: Path | None = None) -> BaseConfig:
    """
    Get global configuration instance.

    Args:
        config_path: Optional path to configuration file

    Returns:
        Configuration instance
    """
    global _config

    if _config is None:
        if config_path and config_path.exists():
            _config = BaseConfig.from_yaml(config_path)
        else:
            _config = BaseConfig()

        _config.validate()

    return _config


def reset_config() -> None:
    """Reset global configuration (mainly for testing)."""
    global _config
    _config = None

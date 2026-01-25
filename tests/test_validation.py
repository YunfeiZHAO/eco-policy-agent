"""
Unit tests for input validation utilities.
"""

import pytest

from eco_policy_agent.exceptions import FileNotFoundError as EcoFileNotFoundError
from eco_policy_agent.exceptions import InvalidQueryError
from eco_policy_agent.utils.validation import (
    InputValidator,
    sanitize_metadata,
    validate_alpha,
    validate_batch_size,
    validate_chunk_size,
    validate_collection_name,
    validate_file_path,
    validate_overlap,
    validate_query,
    validate_search_method,
    validate_similarity_threshold,
    validate_timeout,
    validate_top_k,
)


class TestQueryValidation:
    """Test query validation."""

    def test_valid_query(self):
        """Test a valid query passes validation."""
        query = "What are the trade agreement provisions?"
        result = validate_query(query)
        assert result == query

    def test_empty_query(self):
        """Test empty query is rejected."""
        with pytest.raises(InvalidQueryError) as exc_info:
            validate_query("")
        assert "cannot be empty" in str(exc_info.value)

    def test_query_too_long(self):
        """Test overly long query is rejected."""
        long_query = "test" * 3000  # > 10000 chars
        with pytest.raises(InvalidQueryError) as exc_info:
            validate_query(long_query)
        assert "too long" in str(exc_info.value)

    def test_query_with_script_tags(self):
        """Test malicious script tags are rejected."""
        with pytest.raises(InvalidQueryError) as exc_info:
            validate_query("<script>alert('xss')</script>")
        assert "malicious" in str(exc_info.value)

    def test_query_with_javascript_protocol(self):
        """Test javascript: protocol is rejected."""
        with pytest.raises(InvalidQueryError) as exc_info:
            validate_query("javascript:alert('xss')")
        assert "malicious" in str(exc_info.value)

    def test_query_whitespace_normalization(self):
        """Test excessive whitespace is normalized."""
        query = "What   are    the\t\t\tprovisions?"
        result = validate_query(query)
        assert result == "What are the provisions?"

    def test_non_string_query(self):
        """Test non-string query is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_query(123)


class TestFilePathValidation:
    """Test file path validation."""

    def test_valid_path(self):
        """Test valid path passes."""
        path = validate_file_path("/path/to/document.pdf")
        assert str(path) == "/path/to/document.pdf"

    def test_path_traversal_rejected(self):
        """Test path traversal is rejected."""
        with pytest.raises(InvalidQueryError) as exc_info:
            validate_file_path("../../../etc/passwd")
        assert "traversal" in str(exc_info.value)

    def test_extension_check(self):
        """Test allowed extension check."""
        # Valid extension
        path = validate_file_path(
            "document.pdf",
            allowed_extensions=[".pdf", ".txt"]
        )
        assert path.suffix == ".pdf"

        # Invalid extension
        with pytest.raises(InvalidQueryError) as exc_info:
            validate_file_path(
                "document.exe",
                allowed_extensions=[".pdf", ".txt"]
            )
        assert "extension" in str(exc_info.value)

    def test_must_exist_check(self, tmp_path):
        """Test existence check."""
        # Existing file
        test_file = tmp_path / "test.txt"
        test_file.write_text("test")
        result = validate_file_path(test_file, must_exist=True)
        assert result == test_file

        # Non-existing file
        with pytest.raises(EcoFileNotFoundError):
            validate_file_path(
                "/nonexistent/file.pdf",
                must_exist=True
            )


class TestTopKValidation:
    """Test top_k validation."""

    def test_valid_top_k(self):
        """Test valid top_k values."""
        assert validate_top_k(5) == 5
        assert validate_top_k(1) == 1
        assert validate_top_k(100) == 100

    def test_top_k_too_small(self):
        """Test top_k < 1 is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_top_k(0)

        with pytest.raises(InvalidQueryError):
            validate_top_k(-5)

    def test_top_k_too_large(self):
        """Test top_k > 100 is rejected."""
        with pytest.raises(InvalidQueryError) as exc_info:
            validate_top_k(101)
        assert "cannot exceed 100" in str(exc_info.value)

    def test_top_k_string_converted(self):
        """Test string top_k is converted."""
        assert validate_top_k("10") == 10

    def test_top_k_invalid_string(self):
        """Test invalid string top_k is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_top_k("abc")


class TestAlphaValidation:
    """Test alpha validation."""

    def test_valid_alpha(self):
        """Test valid alpha values."""
        assert validate_alpha(0.0) == 0.0
        assert validate_alpha(0.5) == 0.5
        assert validate_alpha(1.0) == 1.0

    def test_alpha_too_small(self):
        """Test alpha < 0 is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_alpha(-0.1)

    def test_alpha_too_large(self):
        """Test alpha > 1 is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_alpha(1.5)

    def test_alpha_string_converted(self):
        """Test string alpha is converted."""
        assert validate_alpha("0.7") == 0.7


class TestChunkSizeValidation:
    """Test chunk size validation."""

    def test_valid_chunk_size(self):
        """Test valid chunk sizes."""
        assert validate_chunk_size(100) == 100
        assert validate_chunk_size(1000) == 1000
        assert validate_chunk_size(5000) == 5000

    def test_chunk_size_too_small(self):
        """Test chunk size < 50 is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_chunk_size(49)

    def test_chunk_size_too_large(self):
        """Test chunk size > 5000 is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_chunk_size(5001)


class TestOverlapValidation:
    """Test overlap validation."""

    def test_valid_overlap(self):
        """Test valid overlap values."""
        assert validate_overlap(50, 500) == 50
        assert validate_overlap(0, 500) == 0
        assert validate_overlap(400, 500) == 400

    def test_negative_overlap(self):
        """Test negative overlap is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_overlap(-10, 500)

    def test_overlap_exceeds_chunk_size(self):
        """Test overlap >= chunk_size is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_overlap(500, 500)

        with pytest.raises(InvalidQueryError):
            validate_overlap(600, 500)


class TestSimilarityThresholdValidation:
    """Test similarity threshold validation."""

    def test_valid_threshold(self):
        """Test valid thresholds."""
        assert validate_similarity_threshold(0.0) == 0.0
        assert validate_similarity_threshold(0.85) == 0.85
        assert validate_similarity_threshold(1.0) == 1.0

    def test_threshold_out_of_range(self):
        """Test threshold outside 0-1 is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_similarity_threshold(-0.1)

        with pytest.raises(InvalidQueryError):
            validate_similarity_threshold(1.1)


class TestSearchMethodValidation:
    """Test search method validation."""

    def test_valid_methods(self):
        """Test valid search methods."""
        assert validate_search_method("hybrid") == "hybrid"
        assert validate_search_method("vector") == "vector"
        assert validate_search_method("bm25") == "bm25"

    def test_case_insensitive(self):
        """Test method is case-insensitive."""
        assert validate_search_method("HYBRID") == "hybrid"
        assert validate_search_method("Vector") == "vector"

    def test_invalid_method(self):
        """Test invalid method is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_search_method("invalid")


class TestTimeoutValidation:
    """Test timeout validation."""

    def test_valid_timeout(self):
        """Test valid timeouts."""
        assert validate_timeout(30) == 30.0
        assert validate_timeout(60.5) == 60.5

    def test_none_timeout(self):
        """Test None timeout is allowed."""
        assert validate_timeout(None) is None

    def test_negative_timeout(self):
        """Test negative timeout is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_timeout(-10)

    def test_timeout_too_large(self):
        """Test timeout > 3600 is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_timeout(3601)


class TestBatchSizeValidation:
    """Test batch size validation."""

    def test_valid_batch_size(self):
        """Test valid batch sizes."""
        assert validate_batch_size(10) == 10
        assert validate_batch_size(100) == 100
        assert validate_batch_size(1000) == 1000

    def test_batch_size_too_small(self):
        """Test batch size < 1 is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_batch_size(0)

    def test_batch_size_too_large(self):
        """Test batch size > 1000 is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_batch_size(1001)


class TestCollectionNameValidation:
    """Test collection name validation."""

    def test_valid_names(self):
        """Test valid collection names."""
        assert validate_collection_name("documents") == "documents"
        assert validate_collection_name("my_collection") == "my_collection"
        assert validate_collection_name("test-123") == "test-123"

    def test_empty_name(self):
        """Test empty name is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_collection_name("")

    def test_name_too_long(self):
        """Test name > 64 chars is rejected."""
        with pytest.raises(InvalidQueryError):
            validate_collection_name("a" * 65)

    def test_invalid_characters(self):
        """Test invalid characters are rejected."""
        with pytest.raises(InvalidQueryError):
            validate_collection_name("my.collection")

        with pytest.raises(InvalidQueryError):
            validate_collection_name("my collection")

        with pytest.raises(InvalidQueryError):
            validate_collection_name("my/collection")


class TestMetadataSanitization:
    """Test metadata sanitization."""

    def test_valid_metadata(self):
        """Test valid metadata passes through."""
        metadata = {"key": "value", "number": 123}
        result = sanitize_metadata(metadata)
        assert result == metadata

    def test_sensitive_keys_removed(self):
        """Test sensitive keys are removed."""
        metadata = {
            "title": "Test",
            "password": "secret123",
            "api_key": "key123",
        }
        result = sanitize_metadata(metadata)
        assert "title" in result
        assert "password" not in result
        assert "api_key" not in result

    def test_long_string_truncated(self):
        """Test very long strings are truncated."""
        long_string = "a" * 15000
        metadata = {"content": long_string}
        result = sanitize_metadata(metadata)
        assert len(result["content"]) == 10003  # 10000 + "..."

    def test_non_dict_metadata(self):
        """Test non-dict metadata is rejected."""
        with pytest.raises(InvalidQueryError):
            sanitize_metadata("not a dict")


class TestInputValidator:
    """Test InputValidator class."""

    def test_validate_query_params(self):
        """Test query parameter validation."""
        validator = InputValidator()

        result = validator.validate_query_params(
            query="test query",
            top_k=10,
            search_method="hybrid",
            alpha=0.7,
        )

        assert result["query"] == "test query"
        assert result["top_k"] == 10
        assert result["search_method"] == "hybrid"
        assert result["alpha"] == 0.7

    def test_validate_query_params_defaults(self):
        """Test default values are applied."""
        validator = InputValidator(default_top_k=7, default_alpha=0.8)

        result = validator.validate_query_params(
            query="test query",
        )

        assert result["top_k"] == 7
        assert result["alpha"] == 0.8

    def test_validate_query_params_vector_search(self):
        """Test alpha is None for non-hybrid search."""
        validator = InputValidator()

        result = validator.validate_query_params(
            query="test query",
            search_method="vector",
        )

        assert result["alpha"] is None

    def test_validate_indexing_params(self):
        """Test indexing parameter validation."""
        validator = InputValidator()

        result = validator.validate_indexing_params(
            chunk_size=1000,
            chunk_overlap=200,
            chunking_strategy="recursive",
        )

        assert result["chunk_size"] == 1000
        assert result["chunk_overlap"] == 200
        assert result["chunking_strategy"] == "recursive"

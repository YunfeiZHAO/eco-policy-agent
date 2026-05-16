#!/usr/bin/env python3
"""
Test script for Zhipu AI / z.ai (GLM) configuration.

This script verifies that the Zhipu API key is properly configured
and the GLM model can be used successfully.
"""

import os
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from dotenv import load_dotenv

# Load environment variables
load_dotenv()


def test_env_variables():
    """Test that environment variables are set."""
    print("=" * 80)
    print("Testing Environment Variables")
    print("=" * 80)

    # Check for ZHIPU_API_KEY
    zhipu_key = os.getenv("ZHIPU_API_KEY")
    if zhipu_key:
        print(f"✓ ZHIPU_API_KEY is set")
        print(f"  Key preview: {zhipu_key[:10]}...{zhipu_key[-4:]}")
    else:
        print("✗ ZHIPU_API_KEY is not set")
        print("  Please set it in your .env file")

    # Check for OPENAI_API_KEY (fallback)
    openai_key = os.getenv("OPENAI_API_KEY")
    if openai_key:
        print(f"✓ OPENAI_API_KEY is set (fallback)")
        print(f"  Key preview: {openai_key[:10]}...{openai_key[-4:]}")
    else:
        print("✗ OPENAI_API_KEY is not set")

    if not zhipu_key and not openai_key:
        print("\n❌ No API key found!")
        print("\nTo fix this:")
        print("1. Copy .env.example to .env")
        print("2. Add your ZHIPU_API_KEY to the .env file")
        print("3. Run this test again")
        return False

    print("\n✓ At least one API key is configured")
    return True


def test_camelai_integration():
    """Test CamelAI integration with Zhipu/GLM."""
    print("\n" + "=" * 80)
    print("Testing CamelAI Integration")
    print("=" * 80)

    try:
        from camel.types import ModelType, ModelPlatformType
        from camel.models import ModelFactory

        # Check if GLM models are available
        print("\n✓ CamelAI imported successfully")

        # List available GLM models
        glm_models = [m for m in dir(ModelType) if m.startswith("GLM")]
        print(f"\n✓ Available GLM models: {len(glm_models)}")
        print("  Examples:", ", ".join(glm_models[:5]))

        # Check ZHIPU platform
        zhipu_platform = ModelPlatformType.ZHIPU
        print(f"\n✓ ZHIPU platform available: {zhipu_platform}")

        return True

    except Exception as e:
        print(f"\n✗ CamelAI integration failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_model_initialization():
    """Test model initialization with Zhipu API."""
    print("\n" + "=" * 80)
    print("Testing Model Initialization")
    print("=" * 80)

    try:
        from camel.types import ModelType, ModelPlatformType
        from camel.models import ModelFactory
        import os

        # Get API key
        api_key = os.getenv("ZHIPU_API_KEY") or os.getenv("OPENAI_API_KEY")
        if not api_key:
            print("✗ No API key found")
            return False

        # Try to create GLM-4 model
        print("\n🔄 Creating GLM-4 model with ZHIPU platform...")
        model = ModelFactory.create(
            model_platform=ModelPlatformType.ZHIPU,
            model_type=ModelType.GLM_4,
            api_key=api_key,
        )

        print(f"✓ Model created successfully!")
        print(f"  Model type: {type(model)}")
        print(f"  Platform: ZHIPU")
        print(f"  Model: GLM-4")

        return True

    except Exception as e:
        print(f"\n✗ Model initialization failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_policy_agent():
    """Test PolicyDocumentAgent with Zhipu."""
    print("\n" + "=" * 80)
    print("Testing PolicyDocumentAgent")
    print("=" * 80)

    try:
        from eco_policy_agent.rag.pipeline import RAGPipeline
        from eco_policy_agent.agents.policy_agent import PolicyDocumentAgent
        from camel.types import ModelType, ModelPlatformType

        # Create a minimal RAG pipeline
        print("\n🔄 Creating minimal RAG pipeline...")
        pipeline = RAGPipeline(
            embedding_model="all-MiniLM-L6-v2",
            vector_db_path="data/chroma_db_test",
            collection_name="test_zhipu",
        )

        print("✓ RAG pipeline created")

        # Try to create agent
        print("\n🔄 Creating PolicyDocumentAgent with GLM-4...")
        agent = PolicyDocumentAgent(
            rag_pipeline=pipeline,
            model_type=ModelType.GLM_4,
            model_platform=ModelPlatformType.ZHIPU,
        )

        print(f"✓ PolicyDocumentAgent created successfully!")
        print(f"  Model type: {agent.model_type}")
        print(f"  Platform: {agent.model_platform}")

        return True

    except Exception as e:
        print(f"\n✗ PolicyDocumentAgent creation failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run all tests."""
    print("\n" + "=" * 80)
    print("Zhipu AI / z.ai Configuration Test")
    print("=" * 80)

    results = []

    # Run tests
    results.append(("Environment Variables", test_env_variables()))
    results.append(("CamelAI Integration", test_camelai_integration()))

    # Only run subsequent tests if environment is configured
    if results[0][1]:  # If env variables test passed
        results.append(("Model Initialization", test_model_initialization()))
        results.append(("PolicyDocumentAgent", test_policy_agent()))

    # Summary
    print("\n" + "=" * 80)
    print("Test Summary")
    print("=" * 80)

    for test_name, passed in results:
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"{status}: {test_name}")

    all_passed = all(result[1] for result in results)

    print("\n" + "=" * 80)
    if all_passed:
        print("✅ All tests passed! Your Zhipu configuration is ready.")
    else:
        print("⚠️  Some tests failed. Please fix the issues above.")
    print("=" * 80 + "\n")

    return 0 if all_passed else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\n⚠️  Test interrupted")
        sys.exit(130)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

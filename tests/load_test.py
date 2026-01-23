"""
Load testing suite for Eco-Policy-Agent REST API.

Uses Locust to simulate concurrent users and measure performance.
"""

from locust import HttpUser, task, between, events
from locust.runners import MasterRunner
import json
import time


class EcoPolicyAgentUser(HttpUser):
    """Simulated user for load testing."""

    wait_time = between(1, 3)  # Wait 1-3 seconds between tasks

    def on_start(self):
        """Run when a user starts."""
        # Check health
        self.client.get("/health")

    @task(3)
    def query_simple(self):
        """Simple query task (high frequency)."""
        payload = {
            "query": "tariff provisions",
            "top_k": 5,
            "search_method": "hybrid"
        }

        with self.client.post(
            "/api/v1/query",
            json=payload,
            catch_response=True,
            name="Query: Simple"
        ) as response:
            if response.status_code == 200:
                data = response.json()
                if data.get("count", 0) == 0:
                    response.failure("No results returned")
            else:
                response.failure(f"Status code: {response.status_code}")

    @task(2)
    def query_complex(self):
        """Complex query task (medium frequency)."""
        payload = {
            "query": "What are the dispute resolution mechanisms under Article 15?",
            "top_k": 10,
            "search_method": "hybrid",
            "alpha": 0.7
        }

        with self.client.post(
            "/api/v1/query",
            json=payload,
            catch_response=True,
            name="Query: Complex"
        ) as response:
            if response.status_code == 200:
                data = response.json()
                if data.get("duration_seconds", 0) > 5.0:
                    response.failure("Query too slow")
            else:
                response.failure(f"Status code: {response.status_code}")

    @task(1)
    def query_cached(self):
        """Cached query task (low frequency)."""
        # Use same query to test cache
        payload = {
            "query": "intellectual property rights",
            "top_k": 5,
            "search_method": "hybrid",
            "use_cache": True
        }

        with self.client.post(
            "/api/v1/query",
            json=payload,
            catch_response=True,
            name="Query: Cached"
        ) as response:
            if response.status_code != 200:
                response.failure(f"Status code: {response.status_code}")

    @task(1)
    def get_status(self):
        """Get status task."""
        with self.client.get(
            "/api/v1/status",
            catch_response=True,
            name="Get Status"
        ) as response:
            if response.status_code != 200:
                response.failure(f"Status code: {response.status_code}")

    @task(1)
    def get_config(self):
        """Get configuration task."""
        with self.client.get(
            "/api/v1/config",
            catch_response=True,
            name="Get Config"
        ) as response:
            if response.status_code != 200:
                response.failure(f"Status code: {response.status_code}")


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    """Print summary when test stops."""
    if environment.stats.total.fail_ratio > 0.1:
        print(f"\n⚠️  WARNING: High failure rate: {environment.stats.total.fail_ratio:.2%}")
    else:
        print(f"\n✅ Test completed successfully")
        print(f"   Requests: {environment.stats.total.num_requests}")
        print(f"   Failures: {environment.stats.total.num_failures}")
        print(f"   RPS: {environment.stats.total.total_rps:.2f}")
        print(f"   Avg response: {environment.stats.total.avg_response_time:.0f}ms")


class StressTestUser(HttpUser):
    """User for stress testing (higher load)."""

    wait_time = between(0.1, 0.5)  # Minimal wait time

    @task
    def rapid_query(self):
        """Rapid query for stress testing."""
        payload = {
            "query": "trade agreement",
            "top_k": 5
        }

        self.client.post("/api/v1/query", json=payload, name="Stress Query")


if __name__ == "__main__":
    """
    Run load tests:

    # Basic load test (default: 10 users, spawn rate 1)
    locust -f load_test.py

    # With specific options
    locust -f load_test.py --users 50 --spawn-rate 5 --run-time 2m

    # Headless mode (no web UI)
    locust -f load_test.py --headless --users 100 --spawn-rate 10 --run-time 5m

    # Stress test
    locust -f load_test.py --users 500 --spawn-rate 50 -t 3m

    # Single machine master
    locust -f load_test.py --master

    # Worker
    locust -f load_test.py --worker --master-host=<master-ip>
    """
    import sys
    import subprocess

    print("Eco-Policy-Agent Load Testing Suite")
    print("=" * 70)
    print("\nUsage:")
    print("  locust -f load_test.py                          # Web UI mode")
    print("  locust -f load_test.py --headless --users 100   # Headless mode")
    print("  locust -f load_test.py --help                   # All options")
    print("\nInstalling Locust:")
    print("  pip install locust")
    print("=" * 70)

    # Try to run Locust if available
    try:
        subprocess.run(["locust", "--version"], check=True, capture_output=True)
        print("\n✅ Locust is installed. Starting web UI...")
        print("   Open http://localhost:8089")
        subprocess.run(["locust", "-f", __file__])
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("\n❌ Locust not found. Install with: pip install locust")
        sys.exit(1)

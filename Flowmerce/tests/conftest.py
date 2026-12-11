"""Root pytest configuration: registers shared fixture modules from tests/fixtures."""

pytest_plugins = ["tests.fixtures.seo", "tests.fixtures.supabase"]

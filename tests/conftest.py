"""
Pytest configuration and shared fixtures for HybriDFS tests.
"""
import pytest
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import TestingConfig


@pytest.fixture
def test_config():
    """Provide test configuration."""
    return TestingConfig()


@pytest.fixture
def temp_db_path(tmp_path):
    """Provide temporary database path."""
    return str(tmp_path / "test_hybridfs.db")


@pytest.fixture
def temp_storage_path(tmp_path):
    """Provide temporary storage path for worker node."""
    storage_path = tmp_path / "storage"
    storage_path.mkdir()
    return str(storage_path)

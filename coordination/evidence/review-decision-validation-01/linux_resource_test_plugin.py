"""Synthetic resource sample for Linux test diagnostics, not production checks."""
import pytest

@pytest.fixture(autouse=True)
def synthetic_resource_sample(monkeypatch):
    from coordination_runtime import resource_guard
    monkeypatch.setattr(resource_guard, 'sample', lambda paths: {
        'disk_free_bytes': 2 * 1024**3,
        'available_memory_bytes': 2 * 1024**3,
        'memory_load_percent': 10,
    })

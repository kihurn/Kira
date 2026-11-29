import pytest

from va_bakeoff.load import unload_all_models
from va_bakeoff.vram import read_vram


def pytest_configure(config):
    # registered here too, so a test run from the repository root knows the marker
    config.addinivalue_line("markers", "gpu: needs the real GPU and downloaded models")


@pytest.fixture(scope="session")
def clean_gpu():
    """Unload Ollama models so GPU tests start with the memory free."""
    before = read_vram()[1]
    unloaded = unload_all_models("http://localhost:11434")
    print(f"\nfree VRAM {before} MiB -> {read_vram()[1]} MiB after unloading {unloaded}")

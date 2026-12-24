import pytest
@pytest.fixture(name="mock_bluetooth_adapters")
def _a(): yield
@pytest.fixture(autouse=True, name="mock_bluetooth")
def _b(): yield

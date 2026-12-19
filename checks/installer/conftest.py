from importlib.machinery import SourceFileLoader
from types import ModuleType
from unittest.mock import Mock

import pytest

from checks.installer.fixtures import SCRIPT


@pytest.fixture
def installer():
    module = ModuleType("install")
    module.__file__ = str(SCRIPT)
    SourceFileLoader("install", str(SCRIPT)).exec_module(module)
    return module


@pytest.fixture
def probe_output(installer, monkeypatch):
    output = Mock()
    monkeypatch.setattr(installer.seed, "output", output)
    return output

from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import pytest


@pytest.fixture
def installer():
    script = str(Path(__file__).resolve().parents[2] / "installer/__main__.py")
    module = ModuleType("install")
    module.__file__ = script
    SourceFileLoader("install", script).exec_module(module)
    return module


@pytest.fixture
def probe_output(installer, monkeypatch):
    output = Mock()
    monkeypatch.setattr(installer.seed, "output", output)
    return output

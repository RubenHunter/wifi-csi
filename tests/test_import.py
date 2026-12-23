import importlib

import pytest


@pytest.mark.parametrize("name", ["csi", "apps"])
def test_package_imports(name):
    assert importlib.import_module(name).__doc__

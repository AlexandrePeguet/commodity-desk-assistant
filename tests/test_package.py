"""Smallest possible test: the package can be imported from the environment."""

import commodity_desk


def test_package_has_version():
    assert commodity_desk.__version__ == "0.1.0"

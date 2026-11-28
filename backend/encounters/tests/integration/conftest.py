import pytest

from .harness import Stack


@pytest.fixture(scope="module")
def stack(tmp_path_factory):
    instance = Stack(tmp_path_factory.mktemp("avelius-project"))
    try:
        instance.start()
        yield instance
    finally:
        instance.close()

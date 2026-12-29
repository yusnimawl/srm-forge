"""Verify exact window coverage and fail closed on an incomplete prefix."""

import pytest

from examples.converter.r55.run import ENDS, PITCH, START, cached


def test_clock_and_coverage():
    assert START == 2425000 and ENDS[-1] == 5589300
    for j, end in enumerate(ENDS, 1):
        assert end % 100 == 0
        assert 0 <= end - START - PITCH * j < 100


def test_archive_cannot_redispatch(tmp_path):
    with pytest.raises(ValueError, match="missing archived"):
        cached(tmp_path, "absent", {}, lambda: pytest.fail("no new solve"))

import pytest

from eval.metrics import percentile, rate, safe_mean


def test_percentile_and_aggregates():
    values = [10, 20, 30, 40, 50]
    assert percentile(values, 50) == 30
    assert percentile(values, 100) == 50
    assert percentile(values, 95) == pytest.approx(48)
    assert percentile([7], 95) == 7
    assert percentile([], 50) is None
    assert percentile([None, 4.0], 50) == 4.0
    assert safe_mean([1, None, 3]) == 2
    assert safe_mean([None]) is None
    assert rate([True, False, None, True]) == pytest.approx(2 / 3)
    assert rate([]) is None

import sys
from pathlib import Path

# Ensure fixture src directory is on sys.path
_src_dir = str(Path(__file__).resolve().parents[1] / "src")
if _src_dir not in sys.path:
    sys.path.insert(0, _src_dir)

from sample_pkg.core import MetricEngine
from sample_pkg.math import MathHelper


def test_math_helper_divide():
    assert MathHelper.safe_divide(10.0, 2.0) == 5.0
    assert MathHelper.safe_divide(10.0, 0.0) == 0.0
    assert MathHelper.safe_divide(10.0, 0.0, default=-1.0) == -1.0


def test_metric_engine():
    engine = MetricEngine("test")
    res = engine.compute_metrics([10.0, 20.0, 30.0])
    assert res["count"] == 3.0
    assert res["total"] == 60.0
    assert res["mean"] == 20.0


def test_metric_engine_empty():
    engine = MetricEngine("empty")
    res = engine.compute_metrics([])
    assert res["count"] == 0.0
    assert res["mean"] == 0.0

"""Causal service-time estimators; update only after observed completion."""

from collections import deque
from statistics import mean


def percentile(values, q):
    if not values:
        raise ValueError("estimator needs at least one calibration sample")
    xs = sorted(values)
    p = (len(xs) - 1) * q
    lo = int(p)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (p - lo)


class CausalEstimator:
    def predict(self, task_view, now_ms):
        raise NotImplementedError

    def observe(self, completed_service_ms):
        raise NotImplementedError


class RollingEstimator(CausalEstimator):
    def __init__(self, calibration, window=50, quantile=0.9):
        if window < 1 or not calibration:
            raise ValueError("rolling estimator requires a positive window and calibration data")
        self.window = window
        self.quantile = quantile
        self.history = deque((float(x) for x in calibration[-window:]), maxlen=window)

    def predict(self, task_view, now_ms):
        return percentile(self.history, self.quantile)

    def observe(self, completed_service_ms):
        if completed_service_ms <= 0:
            raise ValueError("service time must be positive")
        self.history.append(float(completed_service_ms))


class FixedEstimator(CausalEstimator):
    def __init__(self, calibration, statistic="mean"):
        if not calibration:
            raise ValueError("fixed estimator requires calibration data")
        self.value = mean(calibration) if statistic == "mean" else percentile(calibration, .9)

    def predict(self, task_view, now_ms):
        return self.value

    def observe(self, completed_service_ms):
        # Fixed calibration estimators deliberately do not adapt.
        return None


class EwmaEstimator(CausalEstimator):
    def __init__(self, calibration, alpha=.1):
        if not calibration or not 0 < alpha <= 1:
            raise ValueError("EWMA requires calibration values and alpha in (0, 1]")
        self.value = mean(calibration)
        self.alpha = alpha

    def predict(self, task_view, now_ms):
        return self.value

    def observe(self, completed_service_ms):
        self.value = self.alpha * completed_service_ms + (1 - self.alpha) * self.value


def make_estimator(name, calibration, service_scale=1.0):
    scaled = [float(x) * service_scale for x in calibration]
    if name == "rolling_p90_n50":
        return RollingEstimator(scaled, 50, .9)
    if name == "fixed_mean":
        return FixedEstimator(scaled, "mean")
    if name == "fixed_p90":
        return FixedEstimator(scaled, "p90")
    if name == "ewma_alpha_0_1":
        return EwmaEstimator(scaled, .1)
    raise ValueError(f"unknown estimator: {name}")


"""与 ROS 和文件系统无关的指标计算。"""

import math


def percentile(values, fraction):
    """按相邻排序值线性插值；空样本返回 ``None``。"""
    if not values:
        return None
    values = sorted(values)
    position = (len(values) - 1) * fraction
    index = int(position)
    return values[index] + (values[min(index + 1, len(values) - 1)] - values[index]) * (position - index)


def aoi_metrics(updates, start, end):
    """在给定观察窗口对最新源时间形成的年龄曲线积分。

    :param updates: ``(输出时间, 源帧注入时间)`` 序列，允许乱序抵达。
    :param start: 观察开始时刻。
    :param end: 观察结束时刻，与输出多少无关。
    :returns: 平均/峰值 AoI、覆盖比例、未定义时长、首条输出等待。
    """
    if not math.isfinite(start) or not math.isfinite(end) or end < start:
        raise ValueError("invalid observation window")
    events = sorted(updates)
    if any(not math.isfinite(t) or not math.isfinite(s) or s > t for t, s in events):
        raise ValueError("invalid update timestamp")
    newest = None
    previous = start
    area = coverage = 0.0
    age_segments = []
    peak = None
    for output, source in events:
        if output > end:
            break
        if output < start:
            newest = source if newest is None else max(newest, source)
            continue
        if newest is not None:
            duration = output - previous
            age_start, age_end = previous - newest, output - newest
            area += duration * (age_start + age_end) / 2
            if duration > 0:
                age_segments.append((age_start, age_end, duration))
            coverage += duration
            peak = max(peak if peak is not None else 0, output - newest)
        newest = source if newest is None else max(newest, source)
        peak = max(peak if peak is not None else 0, output - newest)
        previous = output
    if newest is not None:
        duration = end - previous
        age_start, age_end = previous - newest, end - newest
        area += duration * (age_start + age_end) / 2
        if duration > 0:
            age_segments.append((age_start, age_end, duration))
        coverage += duration
        peak = max(peak if peak is not None else 0, end - newest)
    window_duration = end - start
    first = next((t for t, _ in events if t >= start), None)
    p95 = None
    if coverage > 0:
        low = min(segment[0] for segment in age_segments)
        high = max(segment[1] for segment in age_segments)
        target = coverage * .95
        for _ in range(80):
            middle = (low + high) / 2
            elapsed = 0.0
            for left_age, right_age, segment_duration in age_segments:
                if middle >= right_age:
                    elapsed += segment_duration
                elif middle > left_age and right_age > left_age:
                    elapsed += segment_duration * (middle - left_age) / (right_age - left_age)
            if elapsed < target:
                low = middle
            else:
                high = middle
        p95 = high
    return {"aoi_observation_start_sec": start, "aoi_observation_end_sec": end,
            "aoi_coverage_sec": coverage, "aoi_undefined_sec": max(0, window_duration - coverage),
            "aoi_coverage_ratio": coverage / window_duration if window_duration > 0 else None,
            "first_decision_wait_ms": 1000 * (first - start) if first is not None else None,
            "aoi_time_mean_ms": 1000 * area / coverage if coverage > 0 else None,
            "aoi_time_p95_ms": 1000 * p95 if p95 is not None else None,
            "aoi_peak_ms": 1000 * peak if peak is not None else None}

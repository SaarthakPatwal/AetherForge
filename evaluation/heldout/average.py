def moving_average(values: list[float], window: int) -> list[float]:
    """Return the mean of every full window, in order. A window longer than the data gives []."""
    if window < 1:
        raise ValueError("window must be at least 1")
    return [sum(values[i : i + window]) / window for i in range(len(values) - window)]

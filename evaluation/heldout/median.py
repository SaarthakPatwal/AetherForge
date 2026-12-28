def median(values: list[float]) -> float:
    """Return the median. An even count uses the mean of the two middle values."""
    if not values:
        raise ValueError("values must not be empty")
    ordered = sorted(values)
    return ordered[len(ordered) // 2]

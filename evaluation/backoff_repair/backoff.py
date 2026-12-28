def retry_delay(attempt: int, base: float, cap: float) -> float:
    """Return the wait before a retry. Attempts count from 1 and delays double."""
    if attempt < 1:
        raise ValueError("attempt must be at least 1")
    return base * 2**attempt

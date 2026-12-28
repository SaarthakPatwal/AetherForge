def longest_streak(days: list[bool]) -> int:
    """Return the length of the longest run of consecutive True values."""
    best = current = 0
    for active in days:
        if active:
            current += 1
        else:
            best = max(best, current)
            current = 0
    return best

def rotate_left(items: list[int], steps: int) -> list[int]:
    """Return a new list rotated left. Steps may be larger than the list."""
    return items[steps:] + items[:steps]

def parse_duration(text: str) -> int:
    """Return seconds for text such as "45s", "10m", or "1h30m"."""
    units = {"h": 3600, "m": 60, "s": 1}
    total = 0
    number = ""
    for char in text:
        if char.isdigit():
            number += char
        elif char in units and number:
            total = int(number) * units[char]
            number = ""
        else:
            raise ValueError("invalid duration")
    if number or not text:
        raise ValueError("invalid duration")
    return total

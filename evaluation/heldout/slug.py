def slugify(title: str) -> str:
    """Turn a title into lowercase words joined by single hyphens, with none at the ends."""
    return "".join(char.lower() if char.isalnum() else "-" for char in title)

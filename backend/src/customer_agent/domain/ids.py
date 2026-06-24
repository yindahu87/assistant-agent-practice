from secrets import token_urlsafe


def new_id(prefix: str) -> str:
    clean = prefix.strip().lower().replace("-", "_")
    if not clean:
        raise ValueError("prefix must not be empty")
    return f"{clean}_{token_urlsafe(16)}"

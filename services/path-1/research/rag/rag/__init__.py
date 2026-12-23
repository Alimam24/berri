"""Shared lightweight validation for RAG artifacts."""

def require(condition, label):
    if not condition:
        raise ValueError(label)



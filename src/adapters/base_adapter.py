from typing import Protocol

from src.core.state import Evidence


class EffortAdapter(Protocol):
    def read(self, target) -> Evidence:
        """Return a locally observed selection or unknown."""

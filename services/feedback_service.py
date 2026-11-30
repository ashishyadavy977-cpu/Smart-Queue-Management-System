from abc import ABC, abstractmethod
from typing import Any


class FeedbackServiceInterface(ABC):
    """Future feedback contract preserving token ownership checks."""

    @abstractmethod
    def submit(
        self,
        user_id: int,
        token_id: int,
        rating: int,
        comment: str | None,
    ) -> dict[str, Any]:
        """Submit feedback only for an owned, completed token."""
        raise NotImplementedError

    @abstractmethod
    def get_for_token(self, user_id: int, token_id: int) -> dict[str, Any] | None:
        """Return one owned feedback record, if it exists."""
        raise NotImplementedError

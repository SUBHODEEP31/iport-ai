from typing import Protocol


class OCRProvider(Protocol):
    def extract_text(self, image_path: str) -> list[str]:
        """Return text snippets found in an image."""


class NoopOCRProvider:
    def extract_text(self, image_path: str) -> list[str]:
        return []

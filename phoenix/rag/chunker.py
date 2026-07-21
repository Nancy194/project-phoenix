"""Text chunking for RAG.

Splits long documents into smaller pieces suitable for embedding.
"""

from __future__ import annotations


class Chunker:
    """Splits text into chunks for embedding.

    Supports three strategies:
    - fixed: split by character count with optional overlap
    - sentence: split on sentence-ending punctuation, merge into chunk_size
    - recursive: split on double-newline first, then newline, then sentence

    Usage:
        chunker = Chunker(strategy="recursive", chunk_size=500, overlap=50)
        chunks = chunker.split(long_document)
    """

    _SENTENCE_ENDINGS = frozenset({"。", "！", "？", ".", "!", "?"})

    def __init__(
        self,
        strategy: str = "recursive",
        chunk_size: int = 500,
        overlap: int = 50,
    ) -> None:
        self.strategy = strategy
        self.chunk_size = chunk_size
        self.overlap = overlap

    def split(self, text: str) -> list[str]:
        if not text.strip():
            return []
        if self.strategy == "fixed":
            return self._fixed_split(text)
        elif self.strategy == "sentence":
            return self._sentence_split(text)
        elif self.strategy == "recursive":
            return self._recursive_split(text)
        else:
            raise ValueError(f"Unknown strategy: {self.strategy}")

    # ------------------------------------------------------------------
    # Fixed-size split
    # ------------------------------------------------------------------

    def _fixed_split(self, text: str) -> list[str]:
        chunks: list[str] = []
        start = 0
        while start < len(text):
            end = min(start + self.chunk_size, len(text))
            chunks.append(text[start:end].strip())
            next_start = end - self.overlap
            if next_start <= start:
                break
            start = next_start
        return [c for c in chunks if c]

    # ------------------------------------------------------------------
    # Sentence split — split on punctuation, then merge to chunk_size
    # ------------------------------------------------------------------

    def _sentence_split(self, text: str) -> list[str]:
        sentences: list[str] = []
        current = ""
        for char in text:
            current += char
            if char in self._SENTENCE_ENDINGS:
                sentences.append(current.strip())
                current = ""
        if current.strip():
            sentences.append(current.strip())

        return self._merge_sentences(sentences)

    # ------------------------------------------------------------------
    # Recursive split — paragraphs → sentences → merge
    # ------------------------------------------------------------------

    def _recursive_split(self, text: str) -> list[str]:
        # Step 1: split by double newline (paragraphs)
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

        # Step 2: split long paragraphs by newline
        lines: list[str] = []
        for para in paragraphs:
            if len(para) > self.chunk_size:
                lines.extend(p.strip() for p in para.split("\n") if p.strip())
            else:
                lines.append(para)

        # Step 3: split long lines into sentences
        sentences: list[str] = []
        for line in lines:
            if len(line) > self.chunk_size:
                sentences.extend(self._split_by_sentences(line))
            else:
                sentences.append(line)

        # Step 4: merge sentences into full chunks
        return self._merge_sentences(sentences)

    def _split_by_sentences(self, text: str) -> list[str]:
        """Split a long text into sentence-level pieces."""
        pieces: list[str] = []
        current = ""
        for char in text:
            current += char
            if char in self._SENTENCE_ENDINGS:
                pieces.append(current.strip())
                current = ""
        if current.strip():
            pieces.append(current.strip())
        return pieces

    def _merge_sentences(self, sentences: list[str]) -> list[str]:
        """Merge sentence pieces into chunks of chunk_size with overlap."""
        chunks: list[str] = []
        buffer = ""
        for sentence in sentences:
            if len(buffer) + len(sentence) <= self.chunk_size:
                buffer += sentence
            else:
                if buffer:
                    chunks.append(buffer)
                # Start new buffer, include overlap from previous
                if self.overlap > 0 and len(buffer) > self.overlap:
                    buffer = buffer[-self.overlap:] + sentence
                else:
                    buffer = sentence
        if buffer:
            chunks.append(buffer)
        return chunks

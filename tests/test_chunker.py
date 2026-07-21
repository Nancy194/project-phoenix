"""Unit tests for Chunker."""

from __future__ import annotations

from phoenix.rag.chunker import Chunker


class TestFixedSplit:
    def test_text_shorter_than_chunk_size(self):
        chunker = Chunker(strategy="fixed", chunk_size=100, overlap=0)
        chunks = chunker.split("hello")
        assert len(chunks) == 1
        assert chunks[0] == "hello"

    def test_splits_at_chunk_size(self):
        chunker = Chunker(strategy="fixed", chunk_size=10, overlap=0)
        chunks = chunker.split("123456789012345")
        # 15 chars, chunk_size=10 → 2 chunks
        assert len(chunks) == 2

    def test_overlap(self):
        chunker = Chunker(strategy="fixed", chunk_size=5, overlap=2)
        chunks = chunker.split("0123456789")
        assert len(chunks) >= 2
        assert chunks[0] == "01234"
        assert "34567" in chunks[1]


class TestSentenceSplit:
    def test_splits_on_period(self):
        chunker = Chunker(strategy="sentence", chunk_size=5, overlap=0)
        chunks = chunker.split("第一句话。第二句话。第三句话。")
        # Small chunk_size forces each sentence into its own chunk
        assert len(chunks) >= 2

    def test_chinese_punctuation(self):
        chunker = Chunker(strategy="sentence", chunk_size=5, overlap=0)
        chunks = chunker.split("你好！吃了吗？吃了。")
        assert len(chunks) >= 2


class TestRecursiveSplit:
    def test_single_short_paragraph(self):
        chunker = Chunker(strategy="recursive", chunk_size=500, overlap=50)
        chunks = chunker.split("短文本")
        assert len(chunks) == 1
        assert chunks[0] == "短文本"

    def test_splits_on_double_newline_first(self):
        chunker = Chunker(strategy="recursive", chunk_size=5, overlap=0)
        chunks = chunker.split("段落一\n\n段落二")
        # Small chunk_size: each paragraph becomes its own chunk
        assert len(chunks) >= 2

    def test_long_text_produces_multiple_chunks(self):
        chunker = Chunker(strategy="recursive", chunk_size=50, overlap=0)
        text = "段落A有内容。\n\n段落B也有内容。\n\n段落C继续有内容。" * 10
        chunks = chunker.split(text)
        assert len(chunks) > 1
        for chunk in chunks:
            assert len(chunk) <= 60

    def test_empty_text(self):
        chunker = Chunker(strategy="recursive", chunk_size=500, overlap=50)
        chunks = chunker.split("")
        assert chunks == []


class TestStrategies:
    def test_all_strategies_handle_basic_text(self):
        for strategy in ["fixed", "sentence", "recursive"]:
            chunker = Chunker(strategy=strategy, chunk_size=100, overlap=20)
            chunks = chunker.split("Hello world. This is a test.")
            assert len(chunks) >= 1

"""Tests for database module."""
import tempfile
from pathlib import Path
from src.database import Database


def test_create_and_insert():
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "test.db")
        assert db.count() == 0
        ok = db.insert(url="https://example.com/doc1.pdf", title="Test Doc")
        assert ok is True
        assert db.count() == 1
        db.close()


def test_url_duplicate():
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "test.db")
        db.insert(url="https://example.com/doc1.pdf", title="Test")
        ok = db.insert(url="https://example.com/doc1.pdf", title="Test Again")
        assert ok is False
        assert db.count() == 1
        db.close()


def test_hash_dedup():
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "test.db")
        db.insert(url="https://example.com/a.pdf", file_hash_sha256="abc123", file_path="downloads/a.pdf")
        existing = db.hash_exists("abc123")
        assert existing == "downloads/a.pdf"
        # Same hash, different URL should fail
        ok = db.insert(url="https://example.com/b.pdf", file_hash_sha256="abc123", file_path="downloads/b.pdf")
        assert ok is False
        db.close()


def test_url_exists():
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "test.db")
        assert db.url_exists("https://x.com") is False
        db.insert(url="https://x.com")
        assert db.url_exists("https://x.com") is True
        db.close()


def test_context_manager():
    with tempfile.TemporaryDirectory() as tmp:
        with Database(Path(tmp) / "test.db") as db:
            db.insert(url="https://test.com")
            assert db.count() == 1

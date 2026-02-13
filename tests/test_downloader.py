"""Tests for downloader module."""
import tempfile
from pathlib import Path
from src.downloader import sha256_of_bytes, sha256_of_file, sanitize_filename


def test_sha256_bytes():
    h = sha256_of_bytes(b"hello world")
    assert h == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"


def test_sha256_file():
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"hello world")
        f.flush()
        h = sha256_of_file(Path(f.name))
    assert h == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"


def test_sanitize_filename():
    assert sanitize_filename('test<>file?.pdf') == 'test__file_.pdf'
    assert sanitize_filename('') == 'unnamed'
    assert len(sanitize_filename('a' * 300)) == 200


def test_sha256_consistency():
    data = b"test data for hashing"
    assert sha256_of_bytes(data) == sha256_of_bytes(data)

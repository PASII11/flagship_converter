"""Реестр моделей распознавания OCR по языкам."""
import re

from flagship_converter.core.ocr_models import (
    DEFAULT_OCR_LANGUAGE,
    MODELSCOPE_BASE,
    OCR_LANGUAGES,
)


def _all_files():
    return [f for lang in OCR_LANGUAGES.values() for f in (lang.rec_model, lang.rec_keys)]


def test_default_language_is_registered():
    assert DEFAULT_OCR_LANGUAGE in OCR_LANGUAGES


def test_paths_are_relative():
    for f in _all_files():
        assert not f.path.startswith("/"), f.path
        assert ".." not in f.path.split("/"), f.path


def test_sha256_are_hex_digests():
    for f in _all_files():
        assert re.fullmatch(r"[0-9a-f]{64}", f.sha256), f.path


def test_url_points_to_modelscope_path():
    for f in _all_files():
        assert f.url == f"{MODELSCOPE_BASE}/{f.path}"

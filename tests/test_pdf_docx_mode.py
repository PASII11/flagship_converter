"""DocConverter: PDF → DOCX выбирает режим по параметру pdf_docx_mode."""
import pytest

from flagship_converter.core.converters import document


@pytest.fixture
def calls(monkeypatch):
    seen: list[str] = []
    monkeypatch.setattr(
        document, "convert_pdf_pages_to_docx", lambda *a, **k: seen.append("exact")
    )
    monkeypatch.setattr(document, "convert_pdf_to_docx", lambda *a, **k: seen.append("editable"))
    monkeypatch.setattr(document, "_docling_artifacts_path", lambda: None)
    return seen


def _convert(tmp_path, params: dict[str, object]) -> None:
    src = tmp_path / "in.pdf"
    src.write_bytes(b"%PDF-1.4")
    document.DocConverter().convert(src, tmp_path / "out.docx", params, lambda: False)


def test_exact_mode_uses_page_images(tmp_path, calls):
    _convert(tmp_path, {"pdf_docx_mode": "exact"})
    assert calls == ["exact"]


@pytest.mark.parametrize("params", [{}, {"pdf_docx_mode": "editable"}])
def test_default_and_editable_modes_keep_current_chain(tmp_path, calls, params):
    _convert(tmp_path, params)
    assert calls == ["editable"]

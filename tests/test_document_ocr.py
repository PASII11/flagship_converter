"""document.py: OCR docling — движок onnxruntime и модель языка из реестра."""
import pytest

from flagship_converter.core.converters import document
from flagship_converter.core.ocr_models import DEFAULT_OCR_LANGUAGE, OCR_LANGUAGES


def test_ocr_options_use_onnxruntime_without_classifier(tmp_path):
    options = document._ocr_options(tmp_path)
    assert options.backend == "onnxruntime"
    assert options.use_cls is False


def test_ocr_options_point_to_registry_models(tmp_path):
    lang = OCR_LANGUAGES[DEFAULT_OCR_LANGUAGE]
    options = document._ocr_options(tmp_path)
    assert options.rec_model_path == str(tmp_path / "RapidOcr" / lang.rec_model.path)
    assert options.rec_keys_path == str(tmp_path / "RapidOcr" / lang.rec_keys.path)


def test_docling_conversion_uses_ocr_options(tmp_path, monkeypatch):
    import docling.document_converter as docling_converter

    captured = {}

    class FakeConverter:
        def __init__(self, allowed_formats, format_options):
            pdf_option = next(iter(format_options.values()))
            captured["ocr"] = pdf_option.pipeline_options.ocr_options

        def convert(self, source):
            raise RuntimeError("conversion is not under test")

    monkeypatch.setattr(docling_converter, "DocumentConverter", FakeConverter)
    monkeypatch.setattr(document, "_docling_artifacts_path", lambda: tmp_path)

    with pytest.raises(RuntimeError, match="not under test"):
        document._docling_convert_document(tmp_path / "input.pdf")

    assert captured["ocr"] == document._ocr_options(tmp_path)


def test_ocr_options_pin_onnxruntime_to_one_thread(tmp_path):
    options = document._ocr_options(tmp_path)
    assert options.rapidocr_params == {"EngineConfig.onnxruntime.intra_op_num_threads": 1}


def test_ocr_options_leave_detection_models_to_docling_defaults(tmp_path):
    options = document._ocr_options(tmp_path)
    assert options.det_model_path is None
    assert options.cls_model_path is None
    assert options.font_path is None

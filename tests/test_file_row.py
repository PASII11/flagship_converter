"""FileRow: категории, форматы, override, статусы."""
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from flagship_converter.core.models import JobStatus
from flagship_converter.ui.presets import Preset
from flagship_converter.ui.widgets.file_row import OUTPUT_FORMATS, FileRow, get_category


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _img(tmp_path: Path) -> Path:
    f = tmp_path / "a.jpg"
    f.write_bytes(b"x")
    return f


def test_get_category():
    assert get_category(Path("a.jpg")) == "image"
    assert get_category(Path("a.mp3")) == "audio"
    assert get_category(Path("a.mkv")) == "video"
    assert get_category(Path("a.pdf")) == "doc"
    assert get_category(Path("a.xyz")) == "unknown"


def test_default_format_and_convertible(app, tmp_path):
    row = FileRow(_img(tmp_path))
    assert row.category == "image"
    assert row.is_convertible()
    assert row.target_ext == "webp"
    assert row.is_overridden is False
    assert row._expanded is True


def test_set_target_format_does_not_override(app, tmp_path):
    row = FileRow(_img(tmp_path))
    row.set_target_format("png")
    assert row.target_ext == "png"
    assert row.is_overridden is False


def test_apply_preset_sets_format_and_params(app, tmp_path):
    row = FileRow(_img(tmp_path))
    preset = Preset(
        id="mail", name="Почта", builtin=False,
        formats={"image": "jpg"}, image_quality=70,
    )
    row.apply_preset(preset)
    assert row.target_ext == "jpg"
    assert row.job_params["quality"] == 70


def test_preset_combo_filtered_by_category(app, tmp_path):
    row = FileRow(_img(tmp_path))
    row.set_presets([
        Preset(id="i", name="Img", builtin=False, formats={"image": "png"}),
        Preset(id="v", name="Vid", builtin=False, formats={"video": "mp4"}),
    ])
    assert row._preset_box.count() == 2
    assert row._preset_box.findData("i") == 1
    assert row._preset_box.findData("v") == -1


def test_format_change_resets_done_status(app, tmp_path):
    row = FileRow(_img(tmp_path))
    row.set_status(JobStatus.DONE)
    row._format_box.setCurrentText("png")
    assert row.status == JobStatus.PENDING


def test_error_state(app, tmp_path):
    row = FileRow(_img(tmp_path))
    row.set_error("boom")
    assert row.status == JobStatus.FAILED


def test_unknown_file_not_convertible(app, tmp_path):
    f = tmp_path / "a.xyz"
    f.write_bytes(b"x")
    row = FileRow(f)
    assert not row.is_convertible()
    assert row.target_ext == ""


def test_job_params_video_codec_is_an_id(app, tmp_path):
    f = tmp_path / "v.mkv"
    f.write_bytes(b"x")
    row = FileRow(f)
    assert row.job_params["video_codec"] == "h264"
    row._codec.setCurrentIndex(row._codec.findData("h265"))
    assert row.job_params["video_codec"] == "h265"


def test_apply_preset_sets_codec_by_id(app, tmp_path):
    f = tmp_path / "v.mkv"
    f.write_bytes(b"x")
    row = FileRow(f, working_encoders={"h264:cpu", "h265:cpu", "h265:amd"})
    preset = Preset(
        id="v1", name="Video", builtin=False,
        formats={"video": "mp4"}, video_codec="h265", video_accel="amd",
    )
    row.apply_preset(preset)
    assert row.job_params["video_codec"] == "h265"
    assert row.job_params["video_accel"] == "amd"


def test_retranslate_updates_labels_and_error(app, tmp_path):
    from flagship_converter import i18n

    f = tmp_path / "a.jpg"
    f.write_bytes(b"x")
    row = FileRow(f)
    row.set_error("disk full")
    i18n.set_language("en")
    row.retranslate()
    assert row._preset_label.text() == "Preset"
    assert row._quality_label.text() == "Quality"
    assert row._error_label.text() == "Conversion failed: disk full"


def test_retranslate_does_not_mark_row_as_overridden(app, tmp_path):
    from flagship_converter import i18n

    f = tmp_path / "v.mkv"
    f.write_bytes(b"x")
    row = FileRow(f)
    assert row.is_overridden is False
    i18n.set_language("en")
    row.retranslate()
    assert row.is_overridden is False


def test_construct_time_translation(app, tmp_path):
    from flagship_converter import i18n

    i18n.set_language("en")
    f = tmp_path / "a.jpg"
    f.write_bytes(b"x")
    row = FileRow(f)
    assert row._preset_label.text() == "Preset"
    assert "Image" in row._meta.text()


def _video_row(tmp_path, working=None):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    if working is None:
        working = {"h264:cpu", "h265:cpu", "av1:cpu", "h264:amd"}
    return FileRow(f, working_encoders=working)


def test_codec_combo_lists_real_codecs(app, tmp_path):
    row = _video_row(tmp_path)
    items = [row._codec.itemData(i) for i in range(row._codec.count())]
    assert items == ["h264", "h265", "av1"]


def test_accel_combo_only_working(app, tmp_path):
    row = _video_row(tmp_path, working={"h264:cpu", "h264:amd", "h265:amd"})
    items = [row._accel.itemData(i) for i in range(row._accel.count())]
    assert items == ["cpu", "amd"]


def test_accel_items_follow_codec(app, tmp_path):
    row = _video_row(tmp_path, working={"h264:cpu", "h264:amd", "h265:cpu"})
    row._codec.setCurrentIndex(row._codec.findData("h265"))
    items = [row._accel.itemData(i) for i in range(row._accel.count())]
    assert items == ["cpu"]


def test_job_params_include_codec_and_accel(app, tmp_path):
    row = _video_row(tmp_path, working={"h264:cpu", "h264:amd"})
    params = row.job_params
    assert params["video_codec"] == "h264"
    assert params["video_accel"] == "cpu"
    row._accel.setCurrentIndex(row._accel.findData("amd"))
    assert row.job_params["video_accel"] == "amd"


def test_unavailable_accel_falls_back(app, tmp_path):
    row = _video_row(tmp_path, working={"h264:cpu"})
    assert row.job_params["video_accel"] == "cpu"


def test_accel_hidden_for_webm_and_non_video(app, tmp_path):
    row = _video_row(tmp_path)
    row._format_box.setCurrentText("mp4")
    assert row._accel.isVisibleTo(row)
    assert row._codec.isVisibleTo(row)
    row._format_box.setCurrentText("webm")
    assert not row._accel.isVisibleTo(row)
    row._format_box.setCurrentText("mp3")
    assert not row._accel.isVisibleTo(row)


def test_gif_target_shows_gif_controls(app, tmp_path):
    row = _video_row(tmp_path)
    row._format_box.setCurrentText("gif")
    assert row._gif_fps.isVisibleTo(row)
    assert row._gif_width.isVisibleTo(row)
    assert not row._vbitrate.isVisibleTo(row)
    assert not row._codec.isVisibleTo(row)
    assert not row._abitrate.isVisibleTo(row)


def test_audio_target_shows_audio_bitrate(app, tmp_path):
    row = _video_row(tmp_path)
    row._format_box.setCurrentText("mp3")
    assert row._abitrate.isVisibleTo(row)
    assert not row._vbitrate.isVisibleTo(row)
    assert not row._gif_fps.isVisibleTo(row)
    row._format_box.setCurrentText("wav")
    assert not row._abitrate.isVisibleTo(row)


def test_video_target_keeps_video_controls(app, tmp_path):
    row = _video_row(tmp_path)
    row._format_box.setCurrentText("mp4")
    assert row._vbitrate.isVisibleTo(row)
    assert row._codec.isVisibleTo(row)
    assert not row._gif_fps.isVisibleTo(row)
    row._format_box.setCurrentText("webm")
    assert not row._codec.isVisibleTo(row)


def test_job_params_include_gif_settings(app, tmp_path):
    row = _video_row(tmp_path)
    params = row.job_params
    assert params["gif_fps"] == 15
    assert params["gif_width"] == 480
    row._gif_fps.setCurrentText("24")
    row._gif_width.setCurrentIndex(3)  # Оригинал
    params = row.job_params
    assert params["gif_fps"] == 24
    assert params["gif_width"] == 0


def test_rel_subdir_shown_in_meta(app, tmp_path):
    sub = tmp_path / "photos" / "2024"
    sub.mkdir(parents=True)
    f = sub / "a.jpg"
    f.write_bytes(b"x")
    row = FileRow(f, rel_subdir=Path("photos") / "2024")
    assert row.rel_subdir == Path("photos") / "2024"
    assert row._meta.text().startswith("photos/2024 · ")


def test_no_rel_subdir_keeps_meta_format(app, tmp_path):
    f = tmp_path / "a.jpg"
    f.write_bytes(b"x")
    row = FileRow(f)
    assert row.rel_subdir is None
    assert row._meta.text() == "Изображение · 1 Б"


def test_retranslate_keeps_rel_prefix(app, tmp_path):
    from flagship_converter import i18n

    f = tmp_path / "a.jpg"
    f.write_bytes(b"x")
    row = FileRow(f, rel_subdir=Path("photos"))
    i18n.set_language("en")
    row.retranslate()
    assert row._meta.text().startswith("photos · Image")


def _named_row(tmp_path: Path, stem: str) -> FileRow:
    src = tmp_path / f"{stem}.jpg"
    src.write_bytes(b"x")
    return FileRow(src)


def test_long_name_does_not_widen_row(app, tmp_path):
    long_row = _named_row(tmp_path, "имя_файла_" * 9)
    longer_row = _named_row(tmp_path, "имя_файла_" * 15)
    assert longer_row.minimumSizeHint().width() == long_row.minimumSizeHint().width()


def test_long_name_keeps_full_text(app, tmp_path):
    row = _named_row(tmp_path, "имя_файла_" * 15)
    assert row._name.text() == row.file_path.name
    assert row._name.toolTip() == str(row.file_path)


def test_long_rel_subdir_does_not_widen_row(app, tmp_path):
    f = tmp_path / "a.jpg"
    f.write_bytes(b"x")
    row = FileRow(f, rel_subdir=Path("папка_" * 15))
    deeper_row = FileRow(f, rel_subdir=Path("папка_" * 30))
    assert deeper_row.minimumSizeHint().width() == row.minimumSizeHint().width()
    assert deeper_row._meta.toolTip() == deeper_row._meta.text()


def test_heic_and_avif_are_image_category():
    assert get_category(Path("x.heic")) == "image"
    assert get_category(Path("x.heif")) == "image"
    assert get_category(Path("x.avif")) == "image"


def test_avif_in_image_output_formats():
    assert "avif" in OUTPUT_FORMATS["image"]


def test_size_combo_visible_for_video_and_audio_but_not_gif(app, tmp_path):
    row = _video_row(tmp_path)
    row._format_box.setCurrentText("mp4")
    assert row._size_box.isVisibleTo(row)
    assert not row._size_edit.isVisibleTo(row)
    row._format_box.setCurrentText("gif")
    assert not row._size_box.isVisibleTo(row)
    row._format_box.setCurrentText("mp3")
    assert row._size_box.isVisibleTo(row)


def test_size_preset_hides_manual_bitrate(app, tmp_path):
    row = _video_row(tmp_path)
    assert row._vbitrate.isVisibleTo(row)
    assert row.job_params["target_size_bytes"] == 0
    row._size_box.setCurrentIndex(row._size_box.findData(8_000_000))
    assert not row._vbitrate.isVisibleTo(row)
    assert row.job_params["target_size_bytes"] == 8_000_000


def test_explicit_default_format_stays_pinned_when_size_changes(app, tmp_path):
    file = tmp_path / "scan.png"
    file.write_bytes(b"img")
    row = FileRow(file)
    assert row.target_ext == "webp"
    row._format_box.activated.emit(row._format_box.currentIndex())
    row.set_target_size(10_000_000)
    assert row.target_ext == "webp"
    row._format_box.setCurrentIndex(row._format_box.findData("auto"))
    assert row.target_ext == "png"
    row.set_target_size(0)
    assert row.target_ext == "webp"


def test_custom_size_accepts_kb_and_decimals(app, tmp_path):
    row = _video_row(tmp_path)
    row._size_box.setCurrentIndex(row._size_box.findData(-1))
    assert row._size_edit.isVisibleTo(row)
    row._size_edit.setText("250 КБ")
    assert row.job_params["target_size_bytes"] == 250_000
    row._size_edit.setText("2,5")
    assert row.job_params["target_size_bytes"] == 2_500_000
    row._size_edit.setText("abc")
    assert row.size_input_invalid


def _finish_animation(row: FileRow) -> None:
    """Довести анимацию панели до конца без ожидания таймера."""
    row._anim.setCurrentTime(row._anim.totalDuration())


def _done_row(tmp_path: Path) -> FileRow:
    """Раскрытая строка аудиофайла после успешной конвертации."""
    src = tmp_path / "a.wav"
    src.write_bytes(b"x")
    row = FileRow(src)
    _finish_animation(row)
    row.set_status(JobStatus.DONE)
    row.set_output_path(tmp_path / "a.mp3")
    return row


def test_details_fit_content_after_result(app, tmp_path):
    row = _done_row(tmp_path)
    assert row._details.maximumHeight() >= row._details.sizeHint().height()


def test_long_output_path_does_not_widen_row(app, tmp_path):
    row = _done_row(tmp_path)
    # Скрытая панель не учитывает подпись результата; показываем строку без окна на экране.
    row.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    row.show()
    row.set_output_path(tmp_path / ("результат_" * 15 + ".mp3"))
    app.processEvents()
    width = row.minimumSizeHint().width()
    row.set_output_path(tmp_path / ("результат_" * 30 + ".mp3"))
    app.processEvents()
    assert row.minimumSizeHint().width() == width


def test_collapse_still_hides_details(app, tmp_path):
    row = _done_row(tmp_path)
    row.set_expanded(False)
    _finish_animation(row)
    assert row._details.maximumHeight() == 0


def _doc_row(tmp_path: Path, name: str) -> FileRow:
    src = tmp_path / name
    src.write_bytes(b"x")
    return FileRow(src)


def test_pdf_mode_visible_only_for_pdf_to_docx(app, tmp_path):
    pdf_row = _doc_row(tmp_path, "a.pdf")
    pdf_row.set_target_format("docx")
    assert pdf_row._pdf_mode.isVisibleTo(pdf_row)
    assert pdf_row._pdf_mode_label.isVisibleTo(pdf_row)
    pdf_row.set_target_format("md")
    assert not pdf_row._pdf_mode.isVisibleTo(pdf_row)
    assert not pdf_row._pdf_mode_label.isVisibleTo(pdf_row)

    docx_row = _doc_row(tmp_path, "b.docx")
    for fmt in ("pdf", "docx"):
        docx_row.set_target_format(fmt)
        assert not docx_row._pdf_mode.isVisibleTo(docx_row)


def test_pdf_mode_defaults_to_editable_and_feeds_job_params(app, tmp_path):
    row = _doc_row(tmp_path, "a.pdf")
    row.set_target_format("docx")
    assert row.job_params["pdf_docx_mode"] == "editable"
    row._pdf_mode.setCurrentIndex(row._pdf_mode.findData("exact"))
    assert row.job_params["pdf_docx_mode"] == "exact"


def test_pdf_mode_change_does_not_mark_override(app, tmp_path):
    row = _doc_row(tmp_path, "a.pdf")
    row.set_target_format("docx")
    row._pdf_mode.setCurrentIndex(row._pdf_mode.findData("exact"))
    assert row.is_overridden is False


def test_lock_controls_disables_pdf_mode(app, tmp_path):
    row = _doc_row(tmp_path, "a.pdf")
    row.lock_controls(True)
    assert not row._pdf_mode.isEnabled()
    row.lock_controls(False)
    assert row._pdf_mode.isEnabled()


def test_pdf_mode_retranslates(app, tmp_path):
    from flagship_converter import i18n

    row = _doc_row(tmp_path, "a.pdf")
    i18n.set_language("en")
    row.retranslate()
    assert row._pdf_mode_label.text() == "Mode"
    assert row._pdf_mode.itemText(0) == "Editable text"
    assert row._pdf_mode.itemText(1) == "Exact copy"
    assert row._pdf_mode.toolTip() == (
        "Pages as images: looks like the PDF, but the text is not editable"
    )


def test_pdf_mode_change_requeues_done_row(app, tmp_path):
    row = _doc_row(tmp_path, "a.pdf")
    row.set_target_format("docx")
    row.set_progress(100)
    row.set_status(JobStatus.DONE)
    emitted: list[str] = []
    row.format_changed.connect(emitted.append)

    row._pdf_mode.setCurrentIndex(row._pdf_mode.findData("exact"))

    assert row.status == JobStatus.PENDING
    assert row.is_overridden is False
    assert emitted == ["doc"]


def test_pdf_mode_survives_format_switch(app, tmp_path):
    row = _doc_row(tmp_path, "a.pdf")
    row.set_target_format("docx")
    row._pdf_mode.setCurrentIndex(row._pdf_mode.findData("exact"))
    row.set_target_format("md")
    row.set_target_format("docx")
    assert row.job_params["pdf_docx_mode"] == "exact"

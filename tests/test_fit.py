import random
from pathlib import Path
from zipfile import ZipFile

import pymupdf
import pytest
from docx import Document
from PIL import Image

from flagship_converter.core.converters import audio_fit
from flagship_converter.core.converters.image import ImageConverter
from flagship_converter.core.converters.media import MediaInfo
from flagship_converter.core.converters.pdf_fit import fit_pdf
from flagship_converter.core.engine import ConversionEngine
from flagship_converter.core.fit import (
    MB,
    FitError,
    fits_as_is,
    parse_size_text,
    resolve_auto_target,
)
from flagship_converter.core.models import ConversionPlan, JobStatus


def test_decimal_size_and_invalid_values():
    assert parse_size_text("1,5 МБ") == 1_500_000
    assert parse_size_text("200kb") == 200_000
    for value in ("0", "-2", "abc", "0,0001", "5000 МБ", "1,5,5"):
        assert parse_size_text(value) is None


def test_auto_keeps_compatible_file_and_uses_mp3_for_wav(tmp_path):
    for name, expected in (("clip.m4a", "m4a"), ("clip.wav", "mp3")):
        path = tmp_path / name
        path.write_bytes(b"sample")
        assert resolve_auto_target(path, MB) == expected
        assert fits_as_is(path, expected, MB) == (name == "clip.m4a")


def test_auto_preserves_real_transparency(tmp_path):
    path = tmp_path / "source.webp"
    Image.new("RGBA", (32, 32), (1, 2, 3, 90)).save(path, lossless=True)
    assert resolve_auto_target(path, MB) == "png"


def test_wav_plan_and_audio_retries_under_the_limit(tmp_path, monkeypatch):
    assert audio_fit.plan_lossy_fit(272, 10 * MB, "mp3").bitrate_kbps == 256
    commands = []

    def fake_ffmpeg(command, _cancel, _progress):
        commands.append(command)
        size = 10 * MB + 1 if len(commands) == 1 else 7_500
        Path(command[-1]).write_bytes(bytes(size))

    monkeypatch.setattr(audio_fit, "get_ffmpeg_path", lambda: "ffmpeg")
    monkeypatch.setattr(audio_fit, "probe_media_info", lambda _: MediaInfo(272, 1411, 44100, 2))
    monkeypatch.setattr(audio_fit, "run_ffmpeg", fake_ffmpeg)
    report = audio_fit.encode_audio_to_fit(
        tmp_path / "in.wav", tmp_path / "out.mp3", "mp3", 10 * MB, lambda: False, None
    )
    assert [cmd[cmd.index("-b:a") + 1] for cmd in commands] == ["256k", "224k"]
    assert report.final_bytes == 7_500
    with pytest.raises(FitError) as error:
        audio_fit.plan_lossy_fit(3490, 10 * MB, "mp3")
    assert error.value.min_bytes == 14_391_753


def _convert_to_size(source, output, limit, target="auto"):
    engine = ConversionEngine()
    job = engine.build_job(source, output, target, True, {"target_size_bytes": limit})
    assert job is not None
    engine.execute_plan(ConversionPlan([job]), lambda: False, lambda *_: None,
                        lambda *_: None, lambda *_: None)
    return job


def test_compatible_copy_leaves_original_in_place(tmp_path):
    source = tmp_path / "clip.mp3"
    source.write_bytes(b"original")
    job = _convert_to_size(source, tmp_path, MB)
    assert job.status == JobStatus.DONE
    assert job.output_path != source
    assert job.output_path.read_bytes() == source.read_bytes()
    assert job.fit_report and job.fit_report.copied


def test_engine_drops_oversized_output_from_converter(tmp_path, monkeypatch):
    a = tmp_path / "source.bmp"
    a.write_bytes(b"source")

    def convert(_self, _source, output, _params, _cancel, _progress):
        output.write_bytes(bytes(1_001))

    monkeypatch.setattr(ImageConverter, "convert", convert)
    dest = tmp_path / "out"
    job = _convert_to_size(a, dest, 1_000, "jpg")
    assert job.status == JobStatus.FAILED
    assert not list(dest.iterdir())


def test_fit_batch_reserves_all_source_paths_before_generating_outputs(tmp_path):
    bitmap = tmp_path / "photo.bmp"
    jpeg = tmp_path / "photo.jpg"
    Image.new("RGB", (80, 80)).save(bitmap)
    Image.new("RGB", (80, 80), (200, 0, 0)).save(jpeg)
    original = jpeg.read_bytes()
    engine = ConversionEngine()
    plan = engine.build_plan(
        [bitmap, jpeg], tmp_path, "auto", True, 85, False, "192k", "2.5M", "h264", MB,
    )
    assert len(plan.jobs) == 2
    engine.execute_plan(plan, lambda: False, lambda *_: None, lambda *_: None, lambda *_: None)
    assert plan.done_count == 2
    assert jpeg.read_bytes() == original
    assert len({job.output_path for job in plan.jobs}) == 2


def _noise_image(path):
    image = Image.frombytes("RGB", (1000, 800), random.Random(0).randbytes(1000 * 800 * 3))
    image.save(path)


def test_image_fit_keeps_exif_display_orientation(tmp_path):
    image = Image.new("RGB", (400, 200), (170, 30, 50))
    exif = image.getexif()
    exif[274] = 6
    source = tmp_path / "source.jpg"
    image.save(source, exif=exif)
    output = tmp_path / "resized.webp"
    report = ImageConverter().convert(source, output, {"target_size_bytes": 10_000}, lambda: False)
    assert report and 0 < report.final_bytes <= 10_000
    with Image.open(output) as result:
        assert result.size == (200, 400)


def test_pdf_fit_keeps_searchable_text_and_links(tmp_path):
    image = tmp_path / "scan.png"
    _noise_image(image)
    source = tmp_path / "source.pdf"
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((60, 60), "Searchable title")
        page.insert_image(pymupdf.Rect(60, 80, 460, 400), filename=image)
        page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(55, 42, 145, 65),
                          "uri": "https://example.com/"})
        pdf.save(source)
    job = _convert_to_size(source, tmp_path / "out", 350_000)
    assert job.status == JobStatus.DONE, job.error
    assert job.output_path.stat().st_size <= 350_000
    with pymupdf.open(job.output_path) as converted:
        assert converted[0].get_text().strip() == "Searchable title"
        assert converted[0].get_links()[0]["uri"] == "https://example.com/"


def test_pdf_fit_keeps_original_encryption_and_permissions(tmp_path):
    source = tmp_path / "protected.pdf"
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((60, 60), "Protected")
        pdf.save(source, encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner",
                 user_pw="", permissions=pymupdf.PDF_PERM_PRINT)
    dest = tmp_path / "fitted.pdf"
    fit_pdf(source, dest, MB, lambda: False)
    with pymupdf.open(dest) as fitted:
        assert fitted.metadata["encryption"] is not None
        assert fitted.permissions & pymupdf.PDF_PERM_PRINT
        assert not fitted.permissions & pymupdf.PDF_PERM_COPY


@pytest.mark.parametrize("part_name", ["image1", "my%20image"])
def test_docx_rewrites_every_relationship_to_recompressed_png(tmp_path, part_name):
    image = tmp_path / "scan.png"
    _noise_image(image)
    source = tmp_path / "source.docx"
    doc = Document()
    doc.add_paragraph("Editable paragraph")
    doc.add_picture(str(image))
    doc.sections[0].header.paragraphs[0].add_run().add_picture(str(image))
    doc.save(source)
    if part_name != "image1":
        original = source.with_stem("original")
        source.replace(original)
        with ZipFile(original) as before, ZipFile(source, "w") as after:
            for name in before.namelist():
                data = before.read(name)
                if name.endswith(".rels"):
                    data = data.replace(b"media/image1.png", f"media/{part_name}.png".encode())
                after.writestr(name.replace("image1.png", f"{part_name}.png"), data)
    job = _convert_to_size(source, tmp_path / "out", 550_000)
    assert job.status == JobStatus.DONE, job.error
    assert job.output_path.stat().st_size <= 550_000
    assert Document(job.output_path).paragraphs[0].text == "Editable paragraph"
    with ZipFile(job.output_path) as archive:
        assert f"word/media/{part_name}.jpeg" in archive.namelist()
        for part in ("document.xml.rels", "header1.xml.rels"):
            assert f"media/{part_name}.jpeg".encode() in archive.read(f"word/_rels/{part}")
        assert b'Extension="jpeg" ContentType="image/jpeg"' in archive.read("[Content_Types].xml")

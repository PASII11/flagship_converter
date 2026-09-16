"""i18n: flat RU->EN translation lookup and runtime language switching."""
from flagship_converter import i18n


def test_default_language_is_russian():
    assert i18n.current_language() == "ru"


def test_russian_returns_source_text_unchanged():
    i18n.set_language("ru")
    assert i18n.t("Настройки") == "Настройки"


def test_english_returns_translation():
    i18n.set_language("en")
    assert i18n.t("Настройки") == "Settings"


def test_unknown_key_falls_back_to_source_text():
    i18n.set_language("en")
    assert i18n.t("Нет такого текста в словаре") == "Нет такого текста в словаре"


def test_invalid_language_code_falls_back_to_russian():
    i18n.set_language("fr")
    assert i18n.current_language() == "ru"


def test_format_placeholders_survive_translation():
    i18n.set_language("en")
    assert i18n.t("Готово {done}").format(done=3) == "Done 3"


def test_video_gif_keys_translated():
    from flagship_converter.i18n import _TRANSLATIONS

    for key in ("Частота кадров", "Ширина", "Оригинал"):
        assert key in _TRANSLATIONS
        assert _TRANSLATIONS[key]


def test_target_size_keys_translated():
    from flagship_converter.i18n import _TRANSLATIONS

    for key in ("Размер", "Не ограничен", "{n} МБ", "Свой…", " МБ"):
        assert key in _TRANSLATIONS
        assert _TRANSLATIONS[key]


def test_accel_keys_translated():
    from flagship_converter.i18n import _TRANSLATIONS

    for key in ("Ускорение", "Процессор", "Ускорение по умолчанию"):
        assert key in _TRANSLATIONS and _TRANSLATIONS[key]
    assert "Авто (CPU x264)" not in _TRANSLATIONS


def test_pdf_docx_mode_keys_translated():
    from flagship_converter.i18n import _TRANSLATIONS

    for key in (
        "Режим",
        "Редактируемый текст",
        "Точная копия",
        "Страницы как картинки: выглядит как PDF, но текст не редактируется",
    ):
        assert key in _TRANSLATIONS and _TRANSLATIONS[key]

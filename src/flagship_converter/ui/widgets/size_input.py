"""Общие настройки ввода лимита в очереди и пресетах."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QLineEdit

from flagship_converter.core.fit import KB, SIZE_CHOICES_BYTES, format_size, parse_size_text
from flagship_converter.i18n import t

CUSTOM_SIZE = -1
INVALID_SIZE_MESSAGE = "Укажите размер, например 500 КБ или 2,5 МБ"


def fill_size_options(box: QComboBox) -> None:
    box.addItem("", 0)
    for size in SIZE_CHOICES_BYTES:
        box.addItem("", size)
    box.addItem("", CUSTOM_SIZE)
    translate_size_options(box)


def translate_size_options(box: QComboBox) -> None:
    box.setItemText(box.findData(0), t("Не ограничен"))
    for size in SIZE_CHOICES_BYTES:
        box.setItemText(box.findData(size), t("до {size}").format(size=format_size(size)))
    box.setItemText(box.findData(CUSTOM_SIZE), t("Свой…"))


def size_selection(box: QComboBox, edit: QLineEdit) -> int | None:
    value = box.currentData()
    return parse_size_text(edit.text()) if value == CUSTOM_SIZE else int(value)


def set_size_selection(box: QComboBox, edit: QLineEdit, limit: int) -> None:
    index = box.findData(limit)
    if index < 0:
        # Округлённая подпись размера не подходит для значения, сохраняемого в пресет.
        text = f"{limit // KB}.{limit % KB:03d}".rstrip("0").rstrip(".")
        edit.setText(f"{text} {t('КБ')}")
        index = box.findData(CUSTOM_SIZE)
    box.setCurrentIndex(index)

"""Страница пресетов: карточки и встроенный редактор."""
from __future__ import annotations

import uuid

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from flagship_converter.core.encoders import combo_key, resolve_accel
from flagship_converter.core.fit import AUTO_FORMAT, format_size
from flagship_converter.i18n import t
from flagship_converter.ui import theme
from flagship_converter.ui.encoder_registry import EncoderRegistry
from flagship_converter.ui.presets import Preset, PresetStore
from flagship_converter.ui.video_codecs import (
    DEFAULT_VIDEO_ACCEL,
    DEFAULT_VIDEO_CODEC,
    VIDEO_ACCEL_IDS,
    VIDEO_ACCEL_LABELS,
    VIDEO_CODEC_IDS,
    VIDEO_CODEC_LABELS,
)
from flagship_converter.ui.widgets.file_row import OUTPUT_FORMATS
from flagship_converter.ui.widgets.size_input import (
    CUSTOM_SIZE,
    INVALID_SIZE_MESSAGE,
    fill_size_options,
    set_size_selection,
    size_selection,
    translate_size_options,
)

_CATEGORIES = ("image", "audio", "video", "doc")
_CATEGORY_LABELS = {
    "image": "Изображения", "audio": "Аудио",
    "video": "Видео", "doc": "Документы",
}


_NO_FORMAT = "—"


def _summary(preset: Preset) -> str:
    parts = [
        t("Авто") if preset.formats[c] == AUTO_FORMAT else preset.formats[c]
        for c in _CATEGORIES if preset.formats.get(c)
    ]
    if preset.formats.get("image"):
        parts.append(t("качество {q}").format(q=preset.image_quality))
    if preset.formats.get("audio"):
        parts.append(preset.audio_bitrate)
    if preset.formats.get("video"):
        parts.append(preset.video_bitrate)
    if preset.target_size_bytes:
        parts.append(t("до {size}").format(size=format_size(preset.target_size_bytes)))
    return " · ".join(parts) if parts else t("пустой пресет")


class PresetsPage(QWidget):
    apply_requested = Signal(str)

    def __init__(self, store: PresetStore, encoders: EncoderRegistry) -> None:
        super().__init__()
        self._store = store
        self._encoders = encoders
        self._cards: list[QFrame] = []
        self._editing_id: str | None = None
        self._editor_formats: dict[str, str] = {}
        self._build_ui()
        self._on_editor_category(0)
        self._rebuild_cards()
        self.apply_theme()
        store.changed.connect(self._rebuild_cards)
        encoders.updated.connect(self._on_encoders_updated)

    def _build_ui(self) -> None:
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(theme.SPACING["lg"])

        header = QHBoxLayout()
        self._title = QLabel(t("Пресеты"))
        self._new_btn = QPushButton(t("Новый пресет"))
        self._new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._new_btn.clicked.connect(self._start_new)
        header.addWidget(self._title)
        header.addStretch()
        header.addWidget(self._new_btn)
        col.addLayout(header)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        container = QWidget()
        container.setStyleSheet("background: transparent;")
        self._cards_col = QVBoxLayout(container)
        self._cards_col.setContentsMargins(0, 0, 6, 0)
        self._cards_col.setSpacing(theme.SPACING["md"])
        self._cards_col.addStretch()
        self._scroll.setWidget(container)
        col.addWidget(self._scroll, stretch=1)

        self._editor = QFrame()
        self._editor.setObjectName("PresetEditor")
        self._editor.setVisible(False)
        e = QVBoxLayout(self._editor)
        e.setContentsMargins(
            theme.SPACING["lg"], theme.SPACING["lg"],
            theme.SPACING["lg"], theme.SPACING["lg"],
        )
        e.setSpacing(theme.SPACING["md"])
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText(t("Название пресета"))
        e.addWidget(self._name_edit)

        type_row = QHBoxLayout()
        type_row.setSpacing(theme.SPACING["sm"])
        self._cat_label = QLabel(t("Тип файлов"))
        self._cat_box = QComboBox()
        for category in _CATEGORIES:
            self._cat_box.addItem(t(_CATEGORY_LABELS[category]), category)
        self._cat_box.currentIndexChanged.connect(self._on_editor_category)
        self._fmt_label = QLabel(t("Формат"))
        self._fmt_box = QComboBox()
        self._fmt_box.currentIndexChanged.connect(self._on_editor_format)
        type_row.addWidget(self._cat_label)
        type_row.addWidget(self._cat_box)
        type_row.addWidget(self._fmt_label)
        type_row.addWidget(self._fmt_box)
        type_row.addStretch()
        e.addLayout(type_row)

        params_row = QHBoxLayout()
        params_row.setSpacing(theme.SPACING["sm"])
        self._quality_label = QLabel(t("Качество"))
        self._quality = QSpinBox()
        self._quality.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self._quality.setRange(1, 95)
        self._quality.setValue(85)
        self._abitrate_label = QLabel(t("Битрейт аудио"))
        self._abitrate = QComboBox()
        self._abitrate.addItems(["128k", "192k", "256k", "320k"])
        self._abitrate.setCurrentText("192k")
        self._vbitrate_label = QLabel(t("Битрейт видео"))
        self._vbitrate = QComboBox()
        self._vbitrate.addItems(["1M", "2.5M", "5M", "10M", "20M"])
        self._vbitrate.setCurrentText("2.5M")
        self._codec_label = QLabel(t("Кодек"))
        self._codec = QComboBox()
        for codec_id in VIDEO_CODEC_IDS:
            self._codec.addItem(t(VIDEO_CODEC_LABELS[codec_id]), codec_id)
        self._codec.currentIndexChanged.connect(self._rebuild_accel_items)
        self._accel_label = QLabel(t("Ускорение"))
        self._accel = QComboBox()
        self._size_label = QLabel(t("Размер"))
        self._size_box = QComboBox()
        fill_size_options(self._size_box)
        self._size_edit = QLineEdit()
        self._size_edit.setFixedWidth(105)
        self._size_edit.setMaxLength(64)
        self._size_edit.setPlaceholderText(t("напр. 500 КБ"))
        self._size_edit.setAccessibleName(t("Размер"))
        self._size_box.setAccessibleName(t("Размер"))
        for w in (
            self._quality_label, self._quality,
            self._abitrate_label, self._abitrate,
            self._vbitrate_label, self._vbitrate,
            self._codec_label, self._codec,
            self._accel_label, self._accel,
        ):
            params_row.addWidget(w)
        params_row.addStretch()
        e.addLayout(params_row)
        size_row = QHBoxLayout()
        size_row.addWidget(self._size_label)
        size_row.addWidget(self._size_box)
        size_row.addWidget(self._size_edit)
        size_row.addStretch()
        e.addLayout(size_row)
        self._size_box.currentIndexChanged.connect(self._on_size_changed)
        self._size_edit.textChanged.connect(self._on_size_changed)
        self._size_edit.hide()

        buttons = QHBoxLayout()
        self._save_btn = QPushButton(t("Сохранить"))
        self._save_btn.clicked.connect(self._save_editor)
        self._cancel_btn = QPushButton(t("Отмена"))
        self._cancel_btn.clicked.connect(lambda: self._editor.setVisible(False))
        buttons.addStretch()
        buttons.addWidget(self._cancel_btn)
        buttons.addWidget(self._save_btn)
        e.addLayout(buttons)
        col.addWidget(self._editor)


    def _rebuild_cards(self) -> None:
        for card in self._cards:
            card.setParent(None)
            card.deleteLater()
        self._cards.clear()
        for preset in self._store.presets():
            card = self._build_card(preset)
            self._cards_col.insertWidget(self._cards_col.count() - 1, card)
            self._cards.append(card)

    def _build_card(self, preset: Preset) -> QFrame:
        card = QFrame()
        card.setObjectName("PresetCard")
        row = QHBoxLayout(card)
        row.setContentsMargins(
            theme.SPACING["lg"], theme.SPACING["md"],
            theme.SPACING["lg"], theme.SPACING["md"],
        )
        row.setSpacing(theme.SPACING["md"])
        text_col = QVBoxLayout()
        name = QLabel(preset.name + (t("  · встроенный") if preset.builtin else ""))
        name.setObjectName("PresetName")
        summary = QLabel(_summary(preset))
        summary.setObjectName("PresetSummary")
        text_col.addWidget(name)
        text_col.addWidget(summary)
        row.addLayout(text_col, stretch=1)

        apply_btn = QPushButton(t("Применить"))
        apply_btn.clicked.connect(lambda _=False, i=preset.id: self._on_apply(i))
        dup_btn = QPushButton(t("Дублировать"))
        dup_btn.clicked.connect(
            lambda _=False, i=preset.id: self._store.duplicate(i)
        )
        row.addWidget(apply_btn)
        row.addWidget(dup_btn)
        if not preset.builtin:
            edit_btn = QPushButton(t("Редактировать"))
            edit_btn.clicked.connect(
                lambda _=False, i=preset.id: self._start_edit(i)
            )
            del_btn = QPushButton(t("Удалить"))
            del_btn.clicked.connect(
                lambda _=False, i=preset.id: self._store.delete(i)
            )
            row.addWidget(edit_btn)
            row.addWidget(del_btn)
        card.setStyleSheet(self._card_qss())
        return card

    def _on_apply(self, preset_id: str) -> None:
        self.apply_requested.emit(preset_id)


    def _on_editor_category(self, _index: int) -> None:
        category = str(self._cat_box.currentData() or "image")
        self._fmt_box.blockSignals(True)
        self._fmt_box.clear()
        self._fmt_box.addItem(_NO_FORMAT, "")
        limit = size_selection(self._size_box, self._size_edit)
        if limit or self._editor_formats.get(category) == AUTO_FORMAT:
            self._fmt_box.addItem(t("Авто"), AUTO_FORMAT)
        for ext in OUTPUT_FORMATS[category]:
            self._fmt_box.addItem(ext, ext)
        index = self._fmt_box.findData(self._editor_formats.get(category, ""))
        self._fmt_box.setCurrentIndex(max(0, index))
        self._fmt_box.blockSignals(False)
        self._sync_editor_params()

    def _on_editor_format(self, _index: int) -> None:
        category = str(self._cat_box.currentData() or "")
        fmt = self._fmt_box.currentData()
        if not category:
            return
        if fmt:
            self._editor_formats[category] = fmt
        else:
            self._editor_formats.pop(category, None)
        self._sync_editor_params()

    def _on_size_changed(self, *_args: object) -> None:
        self._size_edit.setVisible(self._size_box.currentData() == CUSTOM_SIZE)
        if size_selection(self._size_box, self._size_edit) == 0:
            self._editor_formats = {
                category: ext
                for category, ext in self._editor_formats.items()
                if ext != AUTO_FORMAT
            }
        self._on_editor_category(self._cat_box.currentIndex())

    def _sync_editor_params(self) -> None:
        category = str(self._cat_box.currentData() or "")
        enabled = category in self._editor_formats
        limit = bool(size_selection(self._size_box, self._size_edit))
        for w in (self._quality_label, self._quality):
            w.setVisible(enabled and category == "image" and not limit)
        for w in (self._abitrate_label, self._abitrate):
            w.setVisible(enabled and category == "audio" and not limit)
        for w in (self._vbitrate_label, self._vbitrate):
            w.setVisible(enabled and category == "video" and not limit)
        for w in (
            self._codec_label, self._codec,
            self._accel_label, self._accel,
        ):
            w.setVisible(enabled and category == "video")

    def _on_encoders_updated(self) -> None:
        self._rebuild_accel_items()

    def _rebuild_accel_items(self) -> None:
        """Оставить только ускорения, работающие для выбранного кодека."""
        codec = str(self._codec.currentData() or DEFAULT_VIDEO_CODEC)
        working = self._encoders.working()
        previous = self._accel.currentData()
        self._accel.blockSignals(True)
        self._accel.clear()
        for accel_id in VIDEO_ACCEL_IDS:
            if combo_key(codec, accel_id) in working:
                self._accel.addItem(t(VIDEO_ACCEL_LABELS[accel_id]), accel_id)
        if self._accel.count() == 0:
            self._accel.addItem(t(VIDEO_ACCEL_LABELS["cpu"]), "cpu")
        self._accel.setCurrentIndex(max(0, self._accel.findData(previous)))
        self._accel.blockSignals(False)

    def _start_new(self) -> None:
        self._editing_id = None
        self._name_edit.setText("")
        self._editor_formats = {}
        set_size_selection(self._size_box, self._size_edit, 0)
        self._quality.setValue(85)
        self._abitrate.setCurrentText("192k")
        self._vbitrate.setCurrentText("2.5M")
        self._codec.setCurrentIndex(max(0, self._codec.findData(DEFAULT_VIDEO_CODEC)))
        self._rebuild_accel_items()
        self._accel.setCurrentIndex(max(0, self._accel.findData(DEFAULT_VIDEO_ACCEL)))
        self._cat_box.setCurrentIndex(0)
        self._on_editor_category(0)
        self._editor.setVisible(True)

    def _start_edit(self, preset_id: str) -> None:
        preset = self._store.get(preset_id)
        if preset is None or preset.builtin:
            return
        self._editing_id = preset_id
        self._name_edit.setText(preset.name)
        self._editor_formats = {
            c: f for c, f in preset.formats.items() if f
        }
        set_size_selection(self._size_box, self._size_edit, preset.target_size_bytes)
        self._quality.setValue(preset.image_quality)
        self._abitrate.setCurrentText(preset.audio_bitrate)
        self._vbitrate.setCurrentText(preset.video_bitrate)
        self._codec.setCurrentIndex(max(0, self._codec.findData(preset.video_codec)))
        self._rebuild_accel_items()
        accel = resolve_accel(
            preset.video_accel, preset.video_codec, self._encoders.working()
        )
        self._accel.setCurrentIndex(max(0, self._accel.findData(accel)))
        self._cat_box.setCurrentIndex(0)
        self._on_editor_category(0)
        self._editor.setVisible(True)

    def _save_editor(self) -> None:
        limit = size_selection(self._size_box, self._size_edit)
        if limit is None:
            QMessageBox.warning(self, t("Размер"), t(INVALID_SIZE_MESSAGE))
            return
        name = self._name_edit.text().strip() or t("Без названия")
        preset = Preset(
            id=self._editing_id or str(uuid.uuid4()),
            name=name,
            builtin=False,
            formats=dict(self._editor_formats),
            image_quality=self._quality.value(),
            audio_bitrate=self._abitrate.currentText(),
            video_bitrate=self._vbitrate.currentText(),
            video_codec=self._codec.currentData(),
            video_accel=self._accel.currentData(),
            target_size_bytes=limit,
        )
        if self._editing_id:
            self._store.update(preset)
        else:
            self._store.add(preset)
        self._editor.setVisible(False)


    def retranslate(self) -> None:
        self._title.setText(t("Пресеты"))
        self._new_btn.setText(t("Новый пресет"))
        self._name_edit.setPlaceholderText(t("Название пресета"))
        for i, category in enumerate(_CATEGORIES):
            self._cat_box.setItemText(i, t(_CATEGORY_LABELS[category]))
        self._cat_label.setText(t("Тип файлов"))
        self._fmt_label.setText(t("Формат"))
        self._size_label.setText(t("Размер"))
        self._size_box.setAccessibleName(t("Размер"))
        self._size_edit.setAccessibleName(t("Размер"))
        self._size_edit.setPlaceholderText(t("напр. 500 КБ"))
        translate_size_options(self._size_box)
        self._on_editor_category(self._cat_box.currentIndex())
        self._quality_label.setText(t("Качество"))
        self._abitrate_label.setText(t("Битрейт аудио"))
        self._vbitrate_label.setText(t("Битрейт видео"))
        self._codec_label.setText(t("Кодек"))
        for i, codec_id in enumerate(VIDEO_CODEC_IDS):
            self._codec.setItemText(i, t(VIDEO_CODEC_LABELS[codec_id]))
        self._accel_label.setText(t("Ускорение"))
        self._rebuild_accel_items()
        self._save_btn.setText(t("Сохранить"))
        self._cancel_btn.setText(t("Отмена"))
        self._rebuild_cards()

    def _card_qss(self) -> str:
        p = theme.palette()
        return (
            "QFrame#PresetCard {"
            f"background-color: {p.surface};"
            f"border: 1px solid {p.border};"
            f"border-radius: {theme.RADIUS['panel']}px;"
            "}"
            "QLabel#PresetName {"
            f"color: {p.text_primary}; font-size: 13px; font-weight: 600;"
            "}"
            "QLabel#PresetSummary {"
            f"color: {p.text_secondary}; font-size: 12px; font-weight: 400;"
            "}"
        )

    def apply_theme(self, p: theme.Palette | None = None) -> None:
        p = p or theme.palette()
        self._title.setStyleSheet(theme.text_style(p.text_primary, 20, 700))
        self._new_btn.setStyleSheet(theme.secondary_button_qss(p))
        self._scroll.setStyleSheet(theme.scroll_area_qss(p))
        self._editor.setStyleSheet(theme.panel_qss("PresetEditor", p))
        self._name_edit.setStyleSheet(theme.input_qss(p))
        for w in (
            self._cat_box, self._fmt_box, self._size_box, self._size_edit,
            self._quality, self._abitrate, self._vbitrate, self._codec, self._accel,
        ):
            w.setStyleSheet(theme.input_qss(p))
        for lbl in (
            self._cat_label, self._fmt_label, self._size_label, self._quality_label,
            self._abitrate_label, self._vbitrate_label, self._codec_label,
            self._accel_label,
        ):
            lbl.setStyleSheet(theme.text_style(p.text_secondary, 12, 400))
        self._save_btn.setStyleSheet(theme.secondary_button_qss(p))
        self._cancel_btn.setStyleSheet(theme.ghost_button_qss(p))
        self._rebuild_cards()

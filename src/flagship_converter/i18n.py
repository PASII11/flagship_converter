"""Runtime UI language switching: a flat dictionary keyed by the Russian source text.

Mirrors ui/theme.py's module-global pattern (set_theme_mode/theme_mode) so the
rest of the app wires language the same way it already wires theme.
"""
from __future__ import annotations

_TRANSLATIONS: dict[str, str] = {
    # main_window.py
    "Конвертер": "Converter",
    "Пресеты": "Presets",
    "Настройки": "Settings",
    "Переключить тему": "Switch theme",
    "Тема: Системная": "Theme: System",
    "Тема: Светлая": "Theme: Light",
    "Тема: Тёмная": "Theme: Dark",
    "Тема": "Theme",
    "Дождитесь завершения текущей конвертации": "Wait for the current conversion to finish",
    "Отпустите, чтобы добавить файлы": "Drop to add files",
    "Доступно обновление {version}": "Update available {version}",
    # settings_page.py
    "Папка вывода": "Output folder",
    "converted/ рядом с исходником": "converted/ next to the source file",
    "Фиксированная папка": "Fixed folder",
    "Выбрать папку…": "Choose folder…",
    "Выберите папку для сохранения": "Choose a folder to save to",
    "Добавлять суффикс (1)": "Add suffix (1)",
    "Перезаписывать": "Overwrite",
    "Конфликты имён": "Name conflicts",
    "Система": "System",
    "Светлая": "Light",
    "Тёмная": "Dark",
    "Авто": "Auto",
    "Максимум параллельных задач": "Max parallel tasks",
    "Кодек видео по умолчанию": "Default video codec",
    "Ускорение по умолчанию": "Default acceleration",
    "Язык": "Language",
    "Проверять обновления": "Check for updates",
    # converter_page.py
    "Добавьте файлы или папки, или перетащите их в окно": (
        "Add files or folders, or drag them into the window"
    ),
    "Открыть папку вывода": "Open output folder",
    "Выберите файлы для конвертации": "Choose files to convert",
    "Выберите папку с файлами": "Choose a folder with files",
    "Найдено {n} файлов. Добавить все?": "Found {n} files. Add them all?",
    "В папке не найдено поддерживаемых файлов": "No supported files found in the folder",
    "Выбранный формат недоступен для этого файла.": (
        "The selected format is not available for this file."
    ),
    "Нет поддерживаемых файлов для конвертации": "No supported files to convert",
    "Останавливаю текущие задачи…": "Stopping current tasks…",
    "Готово {done}": "Done {done}",
    "Ошибки {failed}": "Errors {failed}",
    "Отменено {cancelled}": "Cancelled {cancelled}",
    "Готово {done} · В работе {running}": "Done {done} · Running {running}",
    # command_bar.py
    "Добавить файлы": "Add files",
    "Добавить папку": "Add folder",
    "Конвертировать": "Convert",
    "Конвертировать {n}": "Convert {n}",
    "Отменить": "Cancel",
    # task_queue.py
    "Перетащите файлы или папки сюда": "Drag files or folders here",
    "или нажмите кнопку, чтобы выбрать вручную": "or click the button to choose manually",
    "Выбрать файлы": "Choose files",
    "Выбрать папку": "Choose folder",
    # file_row.py
    "Изображение": "Image",
    "Аудио": "Audio",
    "Видео": "Video",
    "Документ": "Document",
    "Неизвестный тип": "Unknown type",
    "Убрать файл из очереди": "Remove file from queue",
    "Пресет": "Preset",
    "Свои настройки": "Custom settings",
    "Качество": "Quality",
    "Битрейт аудио": "Audio bitrate",
    "Битрейт видео": "Video bitrate",
    "Кодек": "Codec",
    "Ускорение": "Acceleration",
    "Процессор": "CPU",
    "Частота кадров": "Frame rate",
    "Ширина": "Width",
    "Оригинал": "Original",
    "Размер": "Size",
    "Не ограничен": "Unlimited",
    "Б": "B",
    "КБ": "KB",
    "МБ": "MB",
    "ГБ": "GB",
    "Не удалось уложиться в заданный размер": "Couldn't fit the file into the chosen size",
    "Меньше {size} для этого файла не получится": "Can't go below {size} for this file",
    "{n} МБ": "{n} MB",
    "Свой…": "Custom…",
    " МБ": " MB",
    "Режим": "Mode",
    "Редактируемый текст": "Editable text",
    "Точная копия": "Exact copy",
    "Страницы как картинки: выглядит как PDF, но текст не редактируется": (
        "Pages as images: looks like the PDF, but the text is not editable"
    ),
    "Сбросить к пресету": "Reset to preset",
    "Копировать текст ошибки": "Copy error text",
    "Открыть": "Open",
    "Папка": "Folder",
    "Не удалось конвертировать: {error}": "Conversion failed: {error}",
    # presets_page.py
    "Изображения": "Images",
    "Документы": "Documents",
    "качество {q}": "quality {q}",
    "пустой пресет": "empty preset",
    "Новый пресет": "New preset",
    "Название пресета": "Preset name",
    "Тип файлов": "File type",
    "Формат": "Format",
    "Сохранить": "Save",
    "Отмена": "Cancel",
    "  · встроенный": "  · built-in",
    "Применить": "Apply",
    "Дублировать": "Duplicate",
    "Редактировать": "Edit",
    "Удалить": "Delete",
    "Без названия": "Untitled",
    # core error messages
    "Конвертер '{name}' не найден": "Converter '{name}' not found",
    "Не удалось открыть изображение: {name}": "Failed to open image: {name}",
    "Ошибка при сохранении {name}: {error}": "Error while saving {name}: {error}",
    "Не удалось открыть stderr процесса FFmpeg": "Failed to open FFmpeg process stderr",
    "Не удалось определить длительность видео": "Failed to detect video duration",
    "Не удалось определить длительность файла": "Failed to detect file duration",
    "{n} кбит/с": "{n} kbps",
    "{n} Гц": "{n} Hz",
    "моно": "mono",
    "{p}% от исходного размера": "{p}% of original dimensions",
    "без потерь": "lossless",
    "картинки {dpi} dpi": "images at {dpi} dpi",
    "картинки до {px} px": "images up to {px} px",
    "напр. 500 КБ": "e.g. 500 KB",
    "до {size}": "up to {size}",
    "Укажите размер, например 500 КБ или 2,5 МБ": "Enter a size, e.g. 500 KB or 2.5 MB",
    "Уже помещается — будет скопирован как есть": "Already fits and will be copied as is",
    "Скопирован как есть": "Copied as is",
    "Готово · {size}": "Done · {size}",
    "В M4A при том же размере звук будет заметно чище": (
        "M4A would sound noticeably cleaner at the same size"
    ),
    "В WebP при том же размере картинка будет заметно лучше": (
        "WebP would look noticeably better at the same size"
    ),
    "Переключить": "Switch",
    "Нет файлов, которые можно сжать до размера": "No files that can be compressed to a size",
    "Сжать до": "Compress to",
    "Размер, например 10 МБ или 500 КБ": "Size, e.g. 10 MB or 500 KB",
    "Не удалось подтвердить получение запроса на сжатие. Проверьте очередь.": (
        "Could not confirm receipt of the compression request. Check the queue."
    ),
    "Целевой размер слишком мал для этой длительности": (
        "Target size is too small for this duration"
    ),
}

_current_language = "ru"


def set_language(code: str) -> None:
    global _current_language
    _current_language = code if code in ("ru", "en") else "ru"


def current_language() -> str:
    return _current_language


def t(text: str) -> str:
    if _current_language == "en":
        return _TRANSLATIONS.get(text, text)
    return text

"""Every user-interface string, in Russian and English.

To add a string, add one ``"area.name": (russian, english)`` entry to STRINGS and
read it with ``tr("area.name")``. Values that vary go in ``{placeholders}``.
Labels on plots and in exported files are not here: they are always English
(see specdecon.core.labels).
"""

from enum import StrEnum


class Language(StrEnum):
    RU = "ru"
    EN = "en"


STRINGS: dict[str, tuple[str, str]] = {
    # Menus and toolbar
    "menu.file": ("Файл", "File"),
    "menu.edit": ("Правка", "Edit"),
    "menu.view": ("Вид", "View"),
    "menu.settings": ("Настройки", "Settings"),
    "action.held_hint": (
        "Подсказка о горизонтальном участке базовой линии",
        "Hint where the baseline is held level",
    ),
    "menu.language": ("Язык / Language", "Language / Язык"),
    "menu.help": ("Справка", "Help"),
    "toolbar.main": ("Панель инструментов", "Toolbar"),
    # Undo and redo. {step} is one of the "history.…" names below; in Russian each is the
    # object of the verb, so it is in the accusative.
    "action.undo": ("Отменить", "Undo"),
    "action.redo": ("Повторить", "Redo"),
    "action.undo_step": ("Отменить: {step}", "Undo {step}"),
    "action.redo_step": ("Повторить: {step}", "Redo {step}"),
    "history.add_anchor": ("добавление опорной точки", "Add anchor"),
    "history.move_anchor": ("перемещение опорной точки", "Move anchor"),
    "history.delete_anchor": ("удаление опорной точки", "Delete anchor"),
    "history.dismiss_baseline_hint": ("скрытие подсказки", "Hide hint"),
    "history.interpolation": ("выбор интерполяции", "Change interpolation"),
    "history.snap": ("переключение привязки к спектру", "Switch snapping"),
    "history.subtract": ("вычитание базовой линии", "Subtract baseline"),
    "history.use_background": ("замену базовой линии фоном", "Use background as baseline"),
    "history.use_manual_baseline": (
        "возврат к ручной базовой линии",
        "Go back to manual baseline",
    ),
    "history.range": ("изменение диапазона", "Change range"),
    "history.reset_range": ("сброс диапазона", "Reset range"),
    "history.saturation": ("изменение порога насыщения", "Change saturation threshold"),
    "history.axis": ("смену оси", "Change axis"),
    "history.custom_axis": ("изменение своей оси X", "Change custom X axis"),
    "history.y_formula": ("изменение формулы Y", "Change Y formula"),
    "history.add_peak": ("добавление пика", "Add peak"),
    "history.accept_suggestion": ("добавление предложенного пика", "Accept suggested peak"),
    "history.move_peak": ("перемещение пика", "Move peak"),
    "history.resize_peak": ("изменение ширины пика", "Resize peak"),
    "history.peak_shape": ("изменение формы пика", "Change peak shape"),
    "history.peak_value": ("ввод значения пика", "Type peak value"),
    "history.peak_lock": ("изменение фиксации", "Change lock"),
    "history.delete_peak": ("удаление пика", "Delete peak"),
    "history.edge_band": ("изменение краевой полосы", "Change edge band"),
    "history.edge_bands_in_percent": (
        "учёт краевых полос в процентах",
        "Change edge bands in Area (%)",
    ),
    "history.fit": ("подгонку", "Fit"),
    "history.apply_template": ("применение шаблона", "Apply template"),
    "history.correct_lamp_step": ("исправление ступеньки", "Correct lamp-change step"),
    "history.remove_lamp_correction": ("отмену исправления ступеньки", "Remove correction"),
    "action.open": ("Открыть спектр…", "Open spectrum…"),
    "action.quit": ("Выход", "Quit"),
    "action.reset_view": ("Показать весь спектр", "Show whole spectrum"),
    # Zooming: the second toolbar row, and the line above the plot.
    "toolbar.zoom": ("Масштаб", "Zoom"),
    "action.zoom_box": ("🔍 Лупа", "🔍 Magnifier"),
    "action.zoom_in": ("Приблизить", "Zoom in"),
    "action.zoom_out": ("Отдалить", "Zoom out"),
    "zoom.hint": (
        "Приблизить: колесо мыши или тачпад (два пальца, щипок) над графиком, либо "
        "«🔍 Лупа». Назад: «Показать весь спектр».",
        "Zoom: mouse wheel or trackpad (two fingers, pinch) over the plot, or "
        "“🔍 Magnifier”. Back: “Show whole spectrum”.",
    ),
    "zoom.hint_box_on": (
        "Обведите место, чтобы приблизить его. Чтобы снова править график, выключите "
        "«🔍 Лупа». Назад: «Показать весь спектр».",
        "Drag a box to enlarge it. To edit on the plot again, turn off "
        "“🔍 Magnifier”. Back: “Show whole spectrum”.",
    ),
    "action.axis_ev": ("Энергия, эВ", "Energy, eV"),
    "action.axis_nm": ("Длина волны, нм", "Wavelength, nm"),
    "action.axis_cm1": ("Волновое число, см⁻¹", "Wavenumber, cm⁻¹"),
    # Each language is listed under its own name in both interfaces.
    "language.ru": ("Русский", "Русский"),
    "language.en": ("English", "English"),
    # About dialog
    # Help menu, in the Windows .exe only: opening files by double-click.
    "action.file_association": (
        "Открывать файлы .specdecon в SpecDecon двойным щелчком…",
        "Open .specdecon files with SpecDecon by double-click…",
    ),
    "association.title": ("Открытие двойным щелчком", "Opening by double-click"),
    "association.explanation": (
        "Здесь можно сделать так, чтобы двойной щелчок по файлу проекта (.specdecon) "
        "или шаблона (.specdecon-template) открывал его этой программой:\n\n{path}\n\n"
        "Настройка действует только для вашей учётной записи Windows, права "
        "администратора не нужны. Если переместить или переименовать файл программы "
        "(в том числе перейти на новую версию), выберите этот пункт меню снова.",
        "Here you can have a double-click on a project (.specdecon) or template "
        "(.specdecon-template) file open it with this program:\n\n{path}\n\n"
        "This is for your Windows account only and needs no administrator rights. If "
        "you move or rename the program's file (a new version included), choose this "
        "menu item again.",
    ),
    "association.register": ("Включить", "Turn on"),
    "association.remove": ("Удалить настройку", "Remove"),
    "association.cancel": ("Отмена", "Cancel"),
    "association.registered": (
        "Готово: теперь двойной щелчок открывает эти файлы в SpecDecon. Если Windows "
        "всё же спросит, чем открыть файл, выберите SpecDecon.",
        "Done: a double-click now opens these files in SpecDecon. If Windows still "
        "asks what to open a file with, choose SpecDecon.",
    ),
    "association.removed": (
        "Настройка удалена: SpecDecon больше не назначен для этих файлов.",
        "Removed: SpecDecon is no longer set to open these files.",
    ),
    "association.failed": (
        "Windows не позволила изменить настройку. Сообщение системы: {details}",
        "Windows did not allow the change. The system says: {details}",
    ),
    "action.about": ("О программе", "About SpecDecon"),
    "about.title": ("О программе", "About SpecDecon"),
    "about.version": ("Версия {version}", "Version {version}"),
    "about.description": (
        "Интерактивное разложение спектров поглощения UV-Vis на пики.",
        "Interactive deconvolution of UV-Vis absorption spectra into peaks.",
    ),
    "about.author": ("Автор", "Author"),
    "about.cite": ("Как цитировать", "How to cite"),
    "about.cite_text": (
        "Если SpecDecon помог в вашей работе, пожалуйста, сошлитесь на него:",
        "If SpecDecon helped your work, please cite it:",
    ),
    "about.copy_citation": ("Скопировать ссылку", "Copy citation"),
    "about.license": ("Лицензия MIT", "MIT License"),
    "about.license_text": (
        "Программу можно свободно использовать, копировать, изменять и распространять, "
        "если сохранять указание об авторских правах и текст лицензии. Она поставляется "
        "«как есть», без каких-либо гарантий.",
        "You may use, copy, change and share this program freely, as long as the copyright "
        "notice and the license text stay with it. It comes “as is”, without any warranty.",
    ),
    "about.notices": ("Лицензии сторонних библиотек…", "Third-party licenses…"),
    "notices.title": ("Лицензии сторонних библиотек", "Third-party licenses"),
    "about.close": ("Закрыть", "Close"),
    # Open dialog
    "dialog.open.title": ("Открыть спектр", "Open spectrum"),
    # "All supported" shows every file: real PerkinElmer exports often have no extension,
    # or dots that are part of the name. The endings are those of core/spectrum.py.
    "dialog.open.filter": (
        "Все поддерживаемые файлы (*);;PerkinElmer ASCII (*.asc *.ASC);;"
        "Текст в два столбца (*.txt *.csv *.dat *.asc *.tsv *.prn *.xy);;Excel (*.xlsx)",
        "All supported files (*);;PerkinElmer ASCII (*.asc *.ASC);;"
        "Two-column text (*.txt *.csv *.dat *.asc *.tsv *.prn *.xy);;Excel (*.xlsx)",
    ),
    # Asked when the x values of a text or Excel file look like energies or wavenumbers.
    "dialog.x_unit.title": ("Единицы по оси X", "Unit of the X values"),
    "dialog.x_unit.question": (
        "Значения X в файле «{file}» лежат от {low} до {high} и похожи на энергии. "
        "Что это?",
        "The X values in “{file}” run from {low} to {high}, which looks like energies. "
        "What are they?",
    ),
    "dialog.x_unit.question_cm1": (
        "Значения X в файле «{file}» лежат от {low} до {high} и могут быть волновыми "
        "числами. Что это?",
        "The X values in “{file}” run from {low} to {high}, which could be wavenumbers. "
        "What are they?",
    ),
    "dialog.x_unit.nm": ("Длина волны, нм", "Wavelength, nm"),
    "dialog.x_unit.ev": ("Энергия, эВ", "Energy, eV"),
    "dialog.x_unit.cm1": ("Волновое число, см⁻¹", "Wavenumber, cm⁻¹"),
    "dialog.x_unit.cancel": ("Отмена", "Cancel"),
    # Project files and unsaved changes
    "action.open_project": ("Открыть проект…", "Open project…"),
    "action.save_project": ("Сохранить проект", "Save project"),
    "action.save_project_as": ("Сохранить проект как…", "Save project as…"),
    "dialog.open_project.title": ("Открыть проект", "Open project"),
    "dialog.open_project.filter": (
        "Проект SpecDecon (*.specdecon);;Все файлы (*)",
        "SpecDecon project (*.specdecon);;All files (*)",
    ),
    "dialog.save_project.title": ("Сохранить проект", "Save project"),
    "dialog.save_project.filter": (
        "Проект SpecDecon (*.specdecon)",
        "SpecDecon project (*.specdecon)",
    ),
    # Templates: how one spectrum was decomposed, to apply to others
    # File → Batch… and File → Build summary from projects…
    "action.batch": ("Пакетная обработка…", "Batch…"),
    "action.build_summary": ("Собрать сводку из проектов…", "Build summary from projects…"),
    "batch.title": ("Пакетная обработка", "Batch"),
    "batch.template": ("Шаблон:", "Template:"),
    "batch.spectra": ("Спектры:", "Spectra:"),
    "batch.folder": ("Папка для результатов:", "Output folder:"),
    "batch.choose": ("Выбрать шаблон…", "Choose template…"),
    "batch.choose_folder": ("Выбрать папку…", "Choose folder…"),
    "batch.add_files": ("Добавить спектры…", "Add spectra…"),
    "batch.remove_files": ("Убрать из списка", "Remove from list"),
    "batch.excel": ("Сохранить и Excel каждого спектра", "Also save each spectrum’s Excel"),
    "batch.png": (
        "Сохранить и график PNG каждого спектра",
        "Also save each spectrum’s PNG figure",
    ),
    "batch.run": ("Запустить", "Run"),
    "batch.cancel": ("Остановить", "Cancel"),
    "batch.column_name": ("Спектр", "Spectrum"),
    "batch.column_status": ("Состояние", "Status"),
    "batch.column_notes": ("Замечания", "Notes"),
    "batch.open": ("Открыть в главном окне", "Open in main window"),
    "batch.hint": (
        "Чтобы поправить спектр вручную, откройте его проект (двойной щелчок по строке), "
        "поправьте и сохраните. Потом «Файл → Собрать сводку из проектов…» соберёт "
        "сводку заново, уже с вашими исправлениями.",
        "To correct a spectrum by hand, open its project (double-click its row), change "
        "it and save it. Then “File → Build summary from projects…” makes the summary "
        "again, with your corrections in it.",
    ),
    "batch.processing": (
        "Обрабатывается {number} из {total}: {file}",
        "Processing {number} of {total}: {file}",
    ),
    "batch.finished": (
        "Готово. Обработано: {done} из {total}. Подогнано: {fitted}, вручную: {manual}, "
        "с ошибкой: {failed}.",
        "Done. Processed: {done} of {total}. Fitted: {fitted}, manual: {manual}, failed: "
        "{failed}.",
    ),
    "batch.stopped": (
        "Остановлено. Обработано: {done} из {total}. Подогнано: {fitted}, вручную: "
        "{manual}, с ошибкой: {failed}. Сделанное сохранено.",
        "Stopped. Processed: {done} of {total}. Fitted: {fitted}, manual: {manual}, "
        "failed: {failed}. What was done is kept.",
    ),
    "batch.summary_saved": ("Сводка: {path}", "Summary: {path}"),
    "batch.summary_failed": (
        "Проекты сохранены, а сводка — нет. {reason}\n\nЕё можно собрать позже: "
        "«Файл → Собрать сводку из проектов…».",
        "The projects were saved, but the summary was not. {reason}\n\nYou can make it "
        "later with “File → Build summary from projects…”.",
    ),
    "batch.no_folder": ("Папки нет: {folder}", "There is no folder {folder}"),
    "batch.bad_template": (
        "Шаблон «{file}» не подходит. {reason}",
        "The template “{file}” cannot be used. {reason}",
    ),
    "batch.existing_title": ("Файлы уже есть", "Files already there"),
    "batch.existing_question": (
        "В папке уже есть файлы, которые запишет эта обработка (всего: {count}):\n\n"
        "{names}\n\n«Заменить все» — записать их заново. «Пропустить имеющиеся» — ни один "
        "не менять: спектр, чей проект уже есть, заново не обрабатывается (в сводку "
        "попадёт этот проект), а новая сводка получит другое имя.",
        "The folder already has files that this batch would write ({count} in all):\n\n"
        "{names}\n\n“Replace all” writes them anew. “Skip existing” changes none of them: "
        "a spectrum whose project is there is not processed again (the summary takes "
        "that project), and the new summary gets another name.",
    ),
    "batch.replace_all": ("Заменить все", "Replace all"),
    "batch.skip_existing": ("Пропустить имеющиеся", "Skip existing"),
    "batch.existing_cancel": ("Отмена", "Cancel"),
    "dialog.batch_template.title": ("Шаблон для обработки", "Template for the batch"),
    "dialog.batch_files.title": ("Спектры для обработки", "Spectra for the batch"),
    "dialog.batch_folder.title": ("Папка для результатов", "Output folder"),
    "dialog.summary_folder.title": ("Папка с проектами", "Folder with the projects"),
    "dialog.save_summary.title": ("Сохранить сводку", "Save the summary"),
    "dialog.save_summary.filter": ("Книга Excel (*.xlsx)", "Excel workbook (*.xlsx)"),
    "summary.done_title": ("Сводка собрана", "Summary made"),
    "summary.done_body": (
        "Проектов в сводке: {count}, из них не открылось: {failed}.\n\n{path}",
        "Projects in the summary: {count}, of which not opened: {failed}.\n\n{path}",
    ),
    "summary.unsaved_title": ("Есть несохранённые изменения", "Unsaved changes"),
    "summary.unsaved_question": (
        "Сводка собирается из файлов, а в проекте «{name}», открытом сейчас, есть "
        "несохранённые изменения.",
        "The summary is made from the files, and the project “{name}”, which is open "
        "now, has changes that are not saved.",
    ),
    "summary.unsaved_save": ("Сохранить и продолжить", "Save and continue"),
    "summary.unsaved_as_saved": ("Взять сохранённый файл", "Use the saved file"),
    "summary.unsaved_cancel": ("Отмена", "Cancel"),
    "error.summary.title": ("Не удалось собрать сводку", "Cannot make the summary"),
    "action.save_template": ("Сохранить шаблон…", "Save template…"),
    "action.apply_template": ("Применить шаблон…", "Apply template…"),
    "dialog.save_template.title": ("Сохранить шаблон", "Save template"),
    "dialog.save_template.filter": (
        "Шаблон SpecDecon (*.specdecon-template)",
        "SpecDecon template (*.specdecon-template)",
    ),
    "dialog.apply_template.title": ("Применить шаблон", "Apply template"),
    "dialog.apply_template.filter": (
        "Шаблон SpecDecon (*.specdecon-template);;Все файлы (*)",
        "SpecDecon template (*.specdecon-template);;All files (*)",
    ),
    "template.saved_title": ("Шаблон сохранён", "Template saved"),
    "template.saved_body": (
        "Шаблон сохранён:\n{path}\n\nСпектра в нём нет.",
        "The template was saved:\n{path}\n\nIt holds no spectrum.",
    ),
    "template.needs_spectrum": (
        "Чтобы применить шаблон «{file}», нужен открытый спектр. Выберите спектр: он "
        "откроется, и к нему будет применён этот шаблон.",
        "A spectrum must be open for the template “{file}” to be applied to. Choose "
        "one: it is opened, and this template is applied to it.",
    ),
    "template.choose_spectrum": ("Выбрать спектр…", "Choose a spectrum…"),
    "template.question": (
        "Что взять из шаблона «{file}»?\n\nВ обоих случаях ось, формулы, диапазон, порог "
        "насыщения и пики берутся из шаблона, а нынешние пики заменяются. Пики не "
        "подгоняются: потом нажмите «Подогнать».\n\n«Базовая линия и пики»: опорные "
        "точки встают на те же места по оси X, на кривую этого спектра, и базовая линия "
        "вычитается.\n\n«Только пики»: ваша базовая линия не меняется.",
        "What should be taken from the template “{file}”?\n\nEither way the axis, "
        "formulas, range, saturation threshold and peaks come from the template, and "
        "the current peaks are replaced. The peaks are not fitted: press Fit "
        "afterwards.\n\n“Baseline and peaks”: the anchors go to the same places along "
        "x, on this spectrum’s own curve, and the baseline is subtracted.\n\n“Peaks "
        "only”: your baseline stays as it is.",
    ),
    "template.question_no_baseline": (
        "Применить шаблон «{file}»?\n\nОсь, формулы, диапазон, порог насыщения и пики "
        "берутся из шаблона, а нынешние пики заменяются. Пики не подгоняются: потом "
        "нажмите «Подогнать».\n\nВ шаблоне нет базовой линии, поэтому ваша не меняется.",
        "Apply the template “{file}”?\n\nThe axis, formulas, range, saturation "
        "threshold and peaks come from the template, and the current peaks are "
        "replaced. The peaks are not fitted: press Fit afterwards.\n\nThe template has "
        "no baseline, so yours stays as it is.",
    ),
    "template.baseline_and_peaks": ("Базовая линия и пики", "Baseline and peaks"),
    "template.peaks_only": (
        "Только пики, оставить мою базовую линию",
        "Peaks only, keep my baseline",
    ),
    "template.apply": ("Применить", "Apply"),
    "template.cancel": ("Отмена", "Cancel"),
    "template.correct_lamp_step": (
        "Исправить ступеньку смены лампы там, где она явная",
        "Correct the lamp-change step, where it is clear",
    ),
    "template.lamp_left_title": ("Ступенька не исправлена", "Step not corrected"),
    "template.lamp_left_body": (
        "Шаблон предусматривает исправление ступеньки смены лампы, но на этом спектре "
        "ничего не исправлено: {reason}.",
        "The template corrects the lamp-change step, but on this spectrum nothing was "
        "corrected: {reason}.",
    ),
    "template.lamp_left.none": (
        "ступенька там не выделяется на фоне шума",
        "no step there stands out from the noise",
    ),
    "template.lamp_left.saturated": (
        "ступеньку не измерить, данные там насыщены",
        "the step cannot be measured, as the data there are saturated",
    ),
    "template.lamp_left.too_noisy": (
        "ступеньку не измерить, данные там слишком шумные",
        "the step cannot be measured, as the data there are too noisy",
    ),
    "template.lamp_left.too_few_points": (
        "ступеньку не измерить, рядом слишком мало точек",
        "the step cannot be measured, as there are too few points beside it",
    ),
    "template.lamp_left.no_lamp_change": (
        "в файле не указана длина волны смены лампы",
        "the file names no lamp-change wavelength",
    ),
    "template.skipped_title": ("Не все опорные точки", "Not all anchors"),
    "template.skipped_body": (
        "Шаблон применён. Пропущено опорных точек: {count}. Они лежат за пределами "
        "данных этого спектра. Проверьте базовую линию.",
        "The template was applied. Anchors left out: {count}. They lie outside the data "
        "of this spectrum. Check the baseline.",
    ),
    "project.unsaved_title": ("Несохранённые изменения", "Unsaved changes"),
    "project.unsaved_question": (
        "В работе «{name}» есть несохранённые изменения. Сохранить их в файл проекта?",
        "The work on “{name}” has unsaved changes. Save them to a project file?",
    ),
    "project.unsaved_save": ("Сохранить", "Save"),
    "project.unsaved_discard": ("Не сохранять", "Don’t save"),
    "project.unsaved_cancel": ("Отмена", "Cancel"),
    "project.fit_not_restored_title": ("Подгонка не восстановлена", "The fit was not restored"),
    "project.fit_not_restored": (
        "Проект открыт, но сохранённая подгонка не совпала с тем, что получается из пиков "
        "и данных в файле. Поэтому её значения не показаны: пики считаются не "
        "подогнанными. Нажмите «Подогнать», чтобы подогнать их снова.",
        "The project is open, but the saved fit does not match what the peaks and data in "
        "the file give. So its numbers are not shown: the peaks count as not fitted. "
        "Press “Fit” to fit them again.",
    ),
    # Spectrum information panel
    "info.title": ("О спектре", "Spectrum information"),
    "info.empty": (
        "Спектр не открыт.\nНажмите «Открыть спектр…».",
        "No spectrum is open.\nClick “Open spectrum…”.",
    ),
    "info.sample_name": ("Образец", "Sample"),
    "info.file_name": ("Файл", "File"),
    "info.sheet": ("Лист", "Sheet"),
    "info.measured_at": ("Измерен", "Measured"),
    "info.analyst": ("Оператор", "Analyst"),
    "info.instrument": ("Прибор", "Instrument"),
    "info.instrument_serial": ("Серийный номер", "Serial number"),
    "info.software": ("Программа прибора", "Instrument software"),
    "info.points": ("Точек", "Points"),
    "info.range": ("Диапазон", "Range"),
    "info.lamp_change": ("Смена лампы", "Lamp change"),
    "info.lamp_correction": ("Поправка ступеньки", "Lamp-step correction"),
    "value.lamp_correction": (
        "{size} A на {wavelength} нм и ниже",
        "{size} A at {wavelength} nm and below",
    ),
    # The lamp-change step, in the range and data panel
    "lamp.found": ("Ступенька {size} A на {wavelength} нм", "Step of {size} A at {wavelength} nm"),
    "lamp.applied": (
        "Исправлена ступенька смены лампы: {size} A на {wavelength} нм и ниже",
        "Lamp-step correction: {size} A at {wavelength} nm and below",
    ),
    "lamp.correct": ("Исправить", "Correct"),
    "lamp.remove": ("Убрать исправление", "Remove correction"),
    "lamp.cannot_measure": (
        "Ступеньку на {wavelength} нм не измерить: {reason}.",
        "The step at {wavelength} nm cannot be measured: {reason}.",
    ),
    "lamp.reason.saturated": ("данные там насыщены", "the data there are saturated"),
    "lamp.reason.too_noisy": ("данные там слишком шумные", "the data there are too noisy"),
    "lamp.reason.too_few_points": (
        "рядом слишком мало точек",
        "there are too few points beside it",
    ),
    "value.first_sheet": (
        "«{name}» — первый из {count}; остальные не читаются",
        "“{name}”: the first of {count}; the others are not read",
    ),
    "value.nm": ("{value} нм", "{value} nm"),
    "value.nm_range": ("{low}–{high} нм", "{low}–{high} nm"),
    # Range, saturation and Y formula panel
    "settings.title": ("Диапазон и данные", "Range and data"),
    "settings.range": ("Рабочий диапазон, {unit}", "Working range, {unit}"),
    "settings.range_hint": (
        "Перетащите пунктирные линии на графике или введите границы и нажмите Enter.",
        "Drag the dashed lines on the plot, or type the bounds and press Enter.",
    ),
    "settings.range_low": ("От", "From"),
    "settings.range_high": ("До", "To"),
    "settings.range_reset": ("Весь диапазон", "Use full range"),
    "settings.saturation": ("Порог насыщения по A", "Saturation threshold in A"),
    "settings.saturation_off": ("не задан", "not set"),
    "settings.saturation_hint": (
        "Точки с A строго выше порога выделяются красным и не участвуют в подгонке; "
        "они не удаляются. Точки, равные порогу, остаются, поэтому предел прибора "
        "10 ничего не исключает: введите чуть меньше, например 9.9.",
        "Only points with A above the threshold are shown in red and left out of the "
        "fit; they are not deleted. Points equal to it stay, so the instrument limit "
        "10 itself excludes nothing: enter a little less, for example 9.9.",
    ),
    "settings.saturation_count": ("Исключено точек: {count}", "Points excluded: {count}"),
    "settings.formula": ("Формула Y", "Y formula"),
    "settings.formula_prefix": ("Y =", "Y ="),
    "settings.formula_insert_lambda": ("Вставить λ", "Insert λ"),
    "settings.formula_hint": (
        "A — поглощение, E — энергия (эВ), λ — длина волны (нм). "
        "Например: A^2, log10(A), sqrt(A*E). Пустое поле — Y = A.",
        "A is absorbance, E is energy (eV), λ is wavelength (nm). "
        "For example: A^2, log10(A), sqrt(A*E). Leave empty for Y = A.",
    ),
    # The custom X axis, in the same panel.
    "settings.x_formula": ("Своя ось X", "Custom X axis"),
    "settings.x_formula_prefix": ("x =", "x ="),
    "settings.x_formula_hint": (
        "Формула от λ (нм) и E (эВ), например 1/λ или E^2. На всём спектре она должна "
        "только расти или только убывать. Пустое поле — обычная ось.",
        "A formula of λ (nm) and E (eV), for example 1/λ or E^2. It must only rise or "
        "only fall over the whole spectrum. Leave empty for a standard axis.",
    ),
    "settings.x_name": ("Название", "Name"),
    "settings.x_unit": ("Единица", "Unit"),
    "settings.x_labels_hint": (
        "Название и единица идут на график и в файлы, как набраны. Без них ось "
        "называется «x (custom)».",
        "The name and unit go on the plot and into exported files as typed. Without "
        "them the axis is called “x (custom)”.",
    ),
    "settings.x_formula_dropped": (
        "Формула x = {formula} не годится для этого спектра: она не везде конечна или "
        "не только растёт либо только убывает. Выбрана ось энергии (эВ).",
        "The formula x = {formula} does not work for this spectrum: it is not finite "
        "everywhere, or does not only rise or only fall. The energy axis (eV) is shown.",
    ),
    "settings.formula_no_values": (
        "Внимание: формула Y не имеет значения ни в одной точке этого спектра, поэтому "
        "график пуст. Измените формулу или очистите поле, чтобы вернуться к Y = A.",
        "Warning: the Y formula has no value at any point of this spectrum, so nothing "
        "is plotted. Change the formula, or clear the field to go back to Y = A.",
    ),
    "settings.formula_undefined": (
        "Формула не определена в точках: {count}. Там на графике пропуски.",
        "The formula is undefined at {count} points; the plot has gaps there.",
    ),
    # Baseline panel
    "baseline.title": ("Базовая линия", "Baseline"),
    "action.baseline_mode": ("Править базовую линию", "Edit baseline"),
    "baseline.hint": (
        "Когда правка включена: щелчок по графику добавляет опорную точку, "
        "перетаскивание двигает её, щелчок правой кнопкой удаляет. "
        "Новая формула Y или другой файл убирают все точки.",
        "While editing is on: click the plot to add an anchor, drag it to move it, "
        "right-click it to delete it. A new Y formula or another file removes all anchors.",
    ),
    "baseline.nm_hint": (
        "Базовая линия всегда строится по энергии (эВ). Поэтому на оси длин волн (нм) или "
        "на своей оси X даже «Line» между двумя точками может выглядеть изогнутой. Это не "
        "ошибка.",
        "The baseline is always interpolated in energy (eV). So on the wavelength (nm) "
        "axis or a custom X axis even “Line” may look curved between two anchors. This "
        "is expected.",
    ),
    "baseline.interpolation": ("Интерполяция", "Interpolation"),
    # The names Origin uses, in both languages.
    "baseline.interpolation.Line": ("Line", "Line"),
    "baseline.interpolation.Spline": ("Spline", "Spline"),
    "baseline.interpolation.BSpline": ("BSpline", "BSpline"),
    "baseline.snap": ("Привязать к спектру", "Snap to spectrum"),
    "baseline.anchor_count": ("Опорных точек: {count}", "Anchors: {count}"),
    "baseline.subtract": ("Вычесть", "Subtract"),
    "baseline.not_subtracted": (
        "Базовая линия ещё не вычтена. Нажмите «Вычесть».",
        "The baseline is not subtracted yet. Press “Subtract”.",
    ),
    "baseline.done": (
        "Базовая линия вычтена. После любого изменения точек нажмите «Вычесть» ещё раз.",
        "The baseline is subtracted. After any change to the anchors, press “Subtract” again.",
    ),
    # Information, not a warning, while the anchors stop short of an end of the fit
    # range: it describes what the app does and leaves the choice to the user (see
    # docs/research/baseline-practice.md).
    "baseline.held": (
        "За крайней опорной точкой ({anchor} {unit}) базовая линия остаётся на её уровне "
        "(штриховая линия). Если сигнал около {end} {unit} — это фон, добавьте там "
        "опорные точки; если это настоящее поглощение, можно вместо этого сузить рабочий "
        "диапазон. Поглощение, растущее к коротким волнам, можно описать краевой полосой "
        "(включается галочкой «Краевые полосы» над таблицей пиков).",
        "Beyond the last anchor ({anchor} {unit}) the baseline stays at its last value "
        "(dashed). If the signal near {end} {unit} is background, add anchors there; if "
        "it is real absorption, you can narrow the working range instead. Absorption "
        "that rises towards short wavelengths can also be described by an edge band "
        "(tick “Edge bands” above the peak table).",
    ),
    "baseline.held_both": (
        "За крайними опорными точками ({anchor_low} и {anchor_high} {unit}) базовая линия "
        "остаётся на их уровне (штриховая линия). Если сигнал около {end_low} или "
        "{end_high} {unit} — это фон, добавьте там опорные точки; если это настоящее "
        "поглощение, можно вместо этого сузить рабочий диапазон. Поглощение, растущее к "
        "коротким волнам, можно описать краевой полосой (включается галочкой «Краевые "
        "полосы» над таблицей пиков).",
        "Beyond the outermost anchors ({anchor_low} and {anchor_high} {unit}) the "
        "baseline stays at their values (dashed). If the signal near {end_low} or "
        "{end_high} {unit} is background, add anchors there; if it is real absorption, "
        "you can narrow the working range instead. Absorption that rises towards short "
        "wavelengths can also be described by an edge band (tick “Edge bands” above "
        "the peak table).",
    ),
    "baseline.held_dismiss": (
        "Не показывать в этом проекте",
        "Don't show again for this project",
    ),
    # The fitted background (core/background.py), below the manual baseline's controls.
    "background.title": ("Гладкий фон для сравнения", "Smooth background to compare"),
    "background.hint": (
        "Фон подгоняется к самому спектру (как он показан, ещё без вычитания) на тех "
        "значениях x, где стоят опорные точки: отметьте ими участки без поглощения. "
        "Высота опорных точек и интерполяция здесь не используются. Ручная базовая "
        "линия остаётся, пока вы не нажмёте «Сделать базовой линией».",
        "The background is fitted to the spectrum itself (as shown, before any "
        "subtraction) at the x of the anchors: mark places without absorption with "
        "them. The anchors' heights and the interpolation are not used. The manual "
        "baseline stays until you press “Use as baseline”.",
    ),
    "background.model": ("Модель", "Model"),
    "background.model.power_law": ("Степенная a·λ⁻ⁿ", "Power law a·λ⁻ⁿ"),
    "background.model.exponential": ("Экспонента a·exp(E/E₀)", "Exponential a·exp(E/E₀)"),
    "background.constant": ("Добавить константу c", "Add a constant c"),
    "background.show": ("Фон рассеяния", "Scattering background"),
    "background.use": ("Сделать базовой линией", "Use as baseline"),
    "background.manual": ("Вернуть ручную линию", "Back to manual baseline"),
    "background.preview": ("Пунктир на графике:", "Dashed on the plot:"),
    "background.in_use": ("Базовая линия сейчас — этот фон:", "The baseline is this background:"),
    "background.cannot": (
        "Базовая линия — фон, но сейчас подогнать его не получается.",
        "The baseline is a background, but it cannot be fitted at the moment.",
    ),
    # {c} is " + c" or nothing.
    "background.formula.power_law": ("y = a·λ^(−n){c}, λ в нм", "y = a·λ^(−n){c}, λ in nm"),
    "background.formula.exponential": (
        "y = a·exp(E/E₀){c}, E в эВ",
        "y = a·exp(E/E₀){c}, E in eV",
    ),
    "background.name.a": ("a", "a"),
    "background.name.n": ("n", "n"),
    "background.name.e0": ("E₀ (эВ)", "E₀ (eV)"),
    "background.name.c": ("c", "c"),
    "background.points": (
        "Подогнано по {count} точкам спектра. ± — одна стандартная ошибка.",
        "Fitted to {count} points of the spectrum. ± is one standard error.",
    ),
    "background.edge_note": (
        "Фон и краевая полоса (таблица пиков, «Краевые полосы») могут описывать один и "
        "тот же подъём к коротким волнам, и деление между ними ненадёжно. Лучше "
        "использовать что-то одно.",
        "A background and an edge band (peak table, “Edge bands”) can describe the same "
        "rise towards short wavelengths, so they can trade off against each other. "
        "Better use one or the other.",
    ),
    # A warning after Subtract. {places} are x ranges such as "540–560, 700–720".
    "background.above": (
        "⚠ Фон проходит выше спектра: {places} {unit}. Базовая линия должна идти под "
        "спектром: поменяйте опорные точки, модель или константу (или верните ручную "
        "линию) и нажмите «Вычесть» ещё раз.",
        "⚠ The background runs above the spectrum at {places} {unit}. A baseline should "
        "run under the spectrum: change the anchors, the model or the constant (or go "
        "back to the manual baseline) and press “Subtract” again.",
    ),
    "baseline.above": (
        "⚠ Базовая линия проходит выше спектра: {places} {unit}. Она должна идти под "
        "спектром: поправьте опорные точки рядом и нажмите «Вычесть» ещё раз.",
        "⚠ The baseline runs above the spectrum at {places} {unit}. It should run under "
        "the spectrum: adjust the anchors nearby and press “Subtract” again.",
    ),
    # Peaks and Fit
    "peaks.title": ("Пики", "Peaks"),
    "action.peak_mode": ("Править пики", "Edit peaks"),
    "action.fit": ("Подогнать", "Fit"),
    "peaks.hint": (
        "Когда правка включена: двойной щелчок по графику добавляет гауссов пик. "
        "Тяните вершину (кружок), чтобы сдвинуть пик, боковой квадрат — чтобы изменить "
        "ширину. Щелчок правой кнопкой по ним удаляет пик. В таблице под графиком можно "
        "выбрать форму пика, ввести числа или зафиксировать их. Смена оси, новая формула Y "
        "или другой файл убирают все пики.",
        "While editing is on: double-click the plot to add a Gaussian peak. Drag its top "
        "(circle) to move it, or a side square to change its width. Right-click one of "
        "them to delete the peak. In the table below the plot you can choose a peak's "
        "shape, type its numbers or lock them. A change of axis, a new Y formula or "
        "another file removes all peaks.",
    ),
    "peaks.count": ("Пиков: {count}", "Peaks: {count}"),
    "peaks.data_subtracted": (
        "Подгонка идёт по спектру с вычтенной базовой линией.",
        "Fit uses the baseline-subtracted spectrum.",
    ),
    "peaks.data_not_subtracted": (
        "Базовая линия не вычтена: подгонка идёт по самому спектру.",
        "No baseline is subtracted: Fit uses the spectrum itself.",
    ),
    "peaks.not_fitted": (
        "Подгонка ещё не выполнена. «Результаты» и экспорт уже показывают расставленные "
        "пики, без погрешностей. «Подогнать» добавит погрешности.",
        "Not fitted yet. “Results” and export already show the peaks as you placed them, "
        "without uncertainties. “Fit” adds uncertainties.",
    ),
    "peaks.fitted": (
        "Подгонка выполнена.\nR² = {r_squared}\nТочек в подгонке: {points}",
        "Fit done.\nR² = {r_squared}\nPoints used: {points}",
    ),
    "peaks.out_of_date": (
        "Пики или данные изменились, поэтому прежний результат подгонки убран. "
        "«Результаты» и экспорт показывают нынешние пики без погрешностей. "
        "Нажмите «Подогнать» ещё раз.",
        "The peaks or the data changed, so the old fit result was removed. “Results” and "
        "export show the current peaks without uncertainties. Press “Fit” again.",
    ),
    "peaks.warning_line": ("⚠ {text}", "⚠ {text}"),  # one fit warning in the panel
    # Suggested peaks, from the second derivative
    "suggest.button": ("Предложить пики", "Suggest peaks"),
    "suggest.button_tip": (
        "Где могут быть пики, в том числе скрытые: по второй производной данных, по "
        "которым подгоняются пики, в рабочем диапазоне. Пики не добавляются сами.",
        "Where peaks may be, hidden ones too: from the second derivative of the data "
        "the peaks are fitted to, within the working range. No peak is added by itself.",
    ),
    "suggest.smoothing": ("Сглаживание (точек)", "Smoothing (points)"),
    "suggest.smoothing_tip": (
        "Ширина окна Савицкого — Голея, нечётное число точек. Чем больше, тем сильнее "
        "сглаживание и тем меньше предложений: слабые и узкие особенности пропадают. "
        "Чем меньше, тем больше предложений, но среди них могут быть следы шума и прибора.",
        "The Savitzky–Golay window, an odd number of points. Larger = smoother, fewer "
        "suggestions: faint and narrow features drop out. Smaller gives more of them, "
        "but some may come from noise and the instrument.",
    ),
    "suggest.row": (
        "S{number}: {place} ({other}), высота {height}",
        "S{number}: {place} ({other}), height {height}",
    ),
    "suggest.accept_tip": (
        "Принять: добавить здесь гауссов пик с высотой данных",
        "Accept: add a Gaussian peak here, as high as the data",
    ),
    "suggest.dismiss_tip": ("Отклонить это предложение", "Dismiss this suggestion"),
    "suggest.accept_all": ("Принять все", "Accept all"),
    "suggest.hint": (
        "Это только предложения: пик появится, если его принять (✓). Ширину и точное "
        "место определит «Подогнать».",
        "These are only suggestions: a peak appears when you accept one (✓). Fit then "
        "finds its width and exact place.",
    ),
    "suggest.nothing_found": (
        "Предложений нет. Попробуйте меньшее сглаживание.",
        "No suggestions. Try less smoothing.",
    ),
    "suggest.none_left": (
        "Все предложения приняты или отклонены.",
        "All suggestions are accepted or dismissed.",
    ),
    "peaks.fit_not_restored": (
        "Сохранённая подгонка не восстановлена: пики не подогнаны. Нажмите «Подогнать».",
        "The saved fit was not restored: the peaks are not fitted. Press “Fit”.",
    ),
    "peaks.axis_title": ("Смена оси", "Change of axis"),
    "peaks.axis_question": (
        "Пики заданы на нынешней оси. При смене оси все пики и результат подгонки "
        "будут удалены.",
        "The peaks are defined on the current axis. Changing the axis removes all peaks "
        "and the fit result.",
    ),
    "peaks.axis_confirm": ("Сменить ось и удалить пики", "Change axis and remove peaks"),
    "peaks.axis_cancel": ("Отмена", "Cancel"),
    # Peak table. Under each value: its standard error after a fit, or a short warning.
    "table.shape": ("Форма", "Shape"),
    "table.edge_toggle": ("Краевые полосы", "Edge bands"),  # shows the column
    "table.edge_band": ("Краевая полоса", "Edge band"),
    "table.edge_check": ("включить", "on"),
    "table.edge_margin": ("запас, эВ", "margin, eV"),
    "table.edge_max_fwhm": ("FWHM≤, эВ", "FWHM≤, eV"),
    "table.edge_hint": (
        "Краевая полоса: центр может лежать за коротковолновым (высокоэнергетическим) "
        "краем рабочего диапазона, а ширина ограничена. Так описывают склон сильной "
        "полосы, центр которой не измерен. Её площадь в основном экстраполирована и не "
        "является площадью разрешённого перехода; в «Area (%)» она по умолчанию не "
        "входит (переключатель — в окне «Результаты»).",
        "Edge band: its center may lie beyond the short-wavelength (high-energy) end of "
        "the working range, and its width is limited. It describes the flank of a strong "
        "band whose center is not measured. Its area is largely extrapolated, not that "
        "of a resolved transition; by default it is left out of “Area (%)” (the switch "
        "is in the Results window).",
    ),
    "table.edge_margin_hint": (
        "Насколько дальше энергии на коротковолновом краю рабочего диапазона может лежать "
        "центр, в эВ (на любой оси X).",
        "How far above the photon energy at the short-wavelength end of the working "
        "range the center may lie, in eV (on every X axis).",
    ),
    "table.edge_max_fwhm_hint": (
        "Наибольшая FWHM в эВ. На оси нм и на своей оси она пересчитана в одно число: "
        "ширину такой полосы с центром на коротковолновом краю рабочего диапазона.",
        "The largest FWHM, in eV. On the nm axis and a custom one it is converted to "
        "one number: the width of such a band centred at the short-wavelength end of "
        "the working range.",
    ),
    "table.shape.gaussian": ("Гаусс", "Gaussian"),
    "table.shape.lorentzian": ("Лоренц", "Lorentzian"),
    "table.shape.voigt": ("Фойгт", "Voigt"),
    "table.center": ("Центр, {unit}", "Center, {unit}"),
    "table.height": ("Высота", "Height"),
    "table.fwhm": ("FWHM, {unit}", "FWHM, {unit}"),
    "table.lorentzian_fraction": ("Доля Лоренца", "Lorentz fraction"),
    "table.caption": (
        "Галочка рядом с числом фиксирует его: «Подогнать» его не изменит.",
        "A tick beside a number locks it: “Fit” will not change it.",
    ),
    "table.lock_hint": (
        "Зафиксировать: «Подогнать» не изменит это значение. Вводить его и тянуть пик "
        "мышью по-прежнему можно.",
        "Lock: “Fit” will not change this value. You can still type it or drag the peak.",
    ),
    "table.delete": ("Удалить", "Delete"),
    "table.note_locked": ("не подбирался", "not fitted"),
    "table.note_error": ("± {error}", "± {error}"),
    "table.note_no_error": ("± —", "± —"),
    "table.other_units_hint": ("В других единицах:", "In other units:"),
    "table.error_hint": ("Стандартная ошибка из подгонки.", "Standard error from the fit."),
    "table.no_error_hint": (
        "Ошибку этого значения оценить не удалось.",
        "The error of this value could not be estimated.",
    ),
    "table.warning.center_at_low_edge": ("⚠ край диапазона", "⚠ at range edge"),
    "table.warning.center_at_high_edge": ("⚠ край диапазона", "⚠ at range edge"),
    "table.warning.height_zero": ("⚠ высота ≈ 0", "⚠ height ≈ 0"),
    "table.warning.fwhm_at_minimum": ("⚠ мин. ширина", "⚠ minimum width"),
    "table.warning.center_at_margin": ("⚠ предел запаса", "⚠ margin limit"),
    "table.warning.fwhm_at_maximum": ("⚠ макс. ширина", "⚠ maximum width"),
    "table.warning.fraction_at_zero": ("⚠ на пределе 0", "⚠ at limit 0"),
    "table.warning.fraction_at_one": ("⚠ на пределе 1", "⚠ at limit 1"),
    # The same warnings in full, in the "Peaks" panel.
    "warning.fit.center_at_low_edge": (
        "Пик {number}: центр упёрся в начало рабочего диапазона (меньший x). Расширьте "
        "диапазон, переместите пик или удалите его.",
        "Peak {number}: the center stopped at the start of the working range (lower x). "
        "Widen the range, or move or delete the peak.",
    ),
    "warning.fit.center_at_high_edge": (
        "Пик {number}: центр упёрся в конец рабочего диапазона (больший x). Расширьте "
        "диапазон, переместите пик или удалите его.",
        "Peak {number}: the center stopped at the end of the working range (higher x). "
        "Widen the range, or move or delete the peak.",
    ),
    "warning.fit.center_at_margin": (
        "Пик {number} (краевая полоса): центр упёрся в дальний конец запаса. Это "
        "значение задано пределом, а не данными: по измеренной части полосы положение "
        "центра определяется плохо. Не считайте его положением перехода. Запас можно "
        "изменить в таблице пиков.",
        "Peak {number} (edge band): the center stopped at the far end of its margin. "
        "The limit set this value, not the data: the measured part of the band does not "
        "say well where its center is. Do not read it as the position of a transition. "
        "You can change the margin in the peak table.",
    ),
    "warning.fit.fwhm_at_maximum": (
        "Пик {number} (краевая полоса): ширина дошла до наибольшей разрешённой FWHM. Это "
        "значение задано пределом, а не данными. Предел можно изменить в таблице пиков.",
        "Peak {number} (edge band): the width reached the largest FWHM it may have. The "
        "limit set this value, not the data. You can change the limit in the peak table.",
    ),
    "warning.fit.height_zero": (
        "Пик {number}: высота ≈ 0, то есть здесь пик не нужен. Удалите его или "
        "переместите и подгоните снова.",
        "Peak {number}: the height is ≈ 0, so the data need no peak here. Delete it, or "
        "move it and fit again.",
    ),
    "warning.fit.fwhm_at_minimum": (
        "Пик {number}: ширина сжалась до наименьшей допустимой — наибольшего шага между "
        "точками в рабочем диапазоне: пик может описывать всего одну-две точки. "
        "Переместите или удалите его, либо измените диапазон.",
        "Peak {number}: the width shrank to its minimum, the widest spacing of the "
        "points in the working range, so the peak may describe only a point or two. "
        "Move or delete it, or change the range.",
    ),
    "warning.fit.fraction_at_zero": (
        "Пик {number}: доля Лоренца дошла до 0 (чистый Гаусс). Проверьте диапазон и "
        "соседние пики или выберите форму «Гаусс».",
        "Peak {number}: the Lorentzian fraction reached 0 (a pure Gaussian). Check the "
        "range and the neighbouring peaks, or choose the Gaussian shape.",
    ),
    "warning.fit.fraction_at_one": (
        "Пик {number}: доля Лоренца дошла до 1 (чистый Лоренц). Проверьте диапазон и "
        "соседние пики или выберите форму «Лоренц».",
        "Peak {number}: the Lorentzian fraction reached 1 (a pure Lorentzian). Check the "
        "range and the neighbouring peaks, or choose the Lorentzian shape.",
    ),
    "warning.fit.errors_note": (
        "Для отмеченных значений ошибки нет. Ошибки остальных рассчитаны так, будто "
        "отмеченные значения (а у пика с высотой ≈ 0 — все) известны точно.",
        "The marked values have no error. The other errors are computed as if the marked "
        "values (for a peak of height ≈ 0, all of its values) were exactly known.",
    ),
    # Results window. Its table headers and formulas are English (core/labels.py).
    "action.results": ("Результаты", "Results"),
    "results.title": ("Результаты подгонки", "Fit results"),
    "results.title_manual": ("Результаты: ручные пики", "Results: manual peaks"),
    "results.tab_table": ("Таблица", "Table"),
    "results.tab_formulas": ("Формулы", "Formulas"),
    "results.no_peaks": (
        "Пиков нет. Добавьте хотя бы один пик.",
        "There are no peaks. Add at least one peak.",
    ),
    # Above the results of peaks that are not fitted. The first line in English is
    # labels.MANUAL_LABEL, which the exported files carry.
    "results.manual": (
        "Пики расставлены вручную — без подгонки, без погрешностей\n"
        "Кнопка «Подогнать» добавит погрешности.",
        "Manual peaks — not fitted, no uncertainties\n“Fit” adds uncertainties.",
    ),
    "results.manual_out_of_date": (
        "Пики расставлены вручную — без подгонки, без погрешностей\n"
        "Пики или данные изменились после подгонки, поэтому здесь нынешние пики. "
        "Нажмите «Подогнать» ещё раз, чтобы получить погрешности.",
        "Manual peaks — not fitted, no uncertainties\n"
        "The peaks or the data changed after the fit, so these are the current peaks. "
        "Press “Fit” again for uncertainties.",
    ),
    "results.statistics": (
        "R² = {r_squared}\nСкорректированный R² = {adjusted}\n"
        "Приведённый χ² (без весов) = {chi}\nТочек в подгонке: {points}\n"
        "Подбираемых параметров: {parameters}\nДиапазон точек в подгонке: {range}",
        "R² = {r_squared}\nAdjusted R² = {adjusted}\n"
        "Reduced χ² (unweighted) = {chi}\nPoints used: {points}\n"
        "Fitted parameters: {parameters}\nRange of the fitted points: {range}",
    ),
    "results.statistics_manual": (
        "R² ручных пиков = {r_squared}\nСкорректированный R² ручных пиков = {adjusted}\n"
        "Приведённый χ² ручных пиков (без весов) = {chi}\nТочек для сравнения: {points}\n"
        "Незафиксированных параметров (не подбирались): {parameters}\n"
        "Диапазон этих точек: {range}",
        "R² (manual peaks) = {r_squared}\nAdjusted R² (manual peaks) = {adjusted}\n"
        "Reduced χ² (unweighted, manual peaks) = {chi}\nPoints compared: {points}\n"
        "Unlocked parameters (none fitted): {parameters}\n"
        "Range of the compared points: {range}",
    ),
    "results.note_manual": (
        "Площадь — аналитический интеграл по всей оси подгонки ({unit}) от −∞ до +∞, а не "
        "только по рабочему диапазону; «%» — доля в {areas}. Центры и "
        "FWHM в других единицах — пересчитанные: FWHM там равна расстоянию между "
        "переведёнными точками на половине высоты. "
        "R² и χ² сравнивают сумму пиков с точками, которые взяла бы подгонка.",
        "The area is the analytic integral over the whole fit axis ({unit}) from −∞ to +∞, "
        "not only over the working range; “%” is the share of {areas}. "
        "Centers and FWHMs in other units are converted: a FWHM there is the distance "
        "between the converted half-maximum points. R² and χ² compare the sum of the "
        "peaks with the points a fit would use.",
    ),
    "results.note": (
        "± — одна стандартная ошибка (с учётом ковариаций). Площадь — аналитический "
        "интеграл по всей оси подгонки ({unit}) от −∞ до +∞, а не только по рабочему "
        "диапазону; «%» — доля в {areas}. Она зависит от всех этих площадей, "
        "поэтому для её ошибки зафиксированные значения и значения на пределе любого пика "
        "считаются точными (†); если у площади самого пика нет ошибки, то нет её и у «%». "
        "Центры и FWHM в других единицах — пересчитанные: FWHM там равна расстоянию между "
        "переведёнными точками на половине высоты. "
        "Наведите курсор на ячейку, чтобы увидеть, как получена её ошибка.",
        "± is one standard error (covariances included). The area is the analytic "
        "integral over the whole fit axis ({unit}) from −∞ to +∞, not only over the "
        "working range; “%” is the share of {areas}. It depends on all "
        "of them, so for its error the locked values and the values at a limit of any "
        "peak are taken as exact (†); a peak whose own area has no error has none for "
        "“%” either. Centers and FWHMs in other units are converted: a FWHM there is "
        "the distance between the converted half-maximum points. "
        "Hover over a cell to see how its error was obtained.",
    ),
    "results.edge_in_percent": (
        "Учитывать краевые полосы в «Area (%)»",
        "Count edge bands in “Area (%)”",
    ),
    "results.edge_note_left_out": (
        "Краевая полоса (пики: {numbers}): центр может лежать за пределами данных, и "
        "площадь в основном экстраполирована — это не разрешённый переход. В «%» она не "
        "входит: проценты — доли в сумме площадей остальных пиков.",
        "Edge band (peaks: {numbers}): it may be centred beyond the data, so its area is "
        "largely extrapolated and is not that of a resolved transition. It is left out "
        "of “%”: the percentages are shares of the sum of the other peaks’ areas.",
    ),
    "results.edge_note_counted": (
        "Краевая полоса (пики: {numbers}): центр может лежать за пределами данных, и "
        "площадь в основном экстраполирована — это не разрешённый переход. По вашему "
        "выбору она входит в «%», поэтому все проценты зависят от этой экстраполяции.",
        "Edge band (peaks: {numbers}): it may be centred beyond the data, so its area is "
        "largely extrapolated and is not that of a resolved transition. You chose to "
        "count it in “%”, so every percentage depends on that extrapolation.",
    ),
    "results.areas_all": ("сумме площадей всех пиков", "the sum of all peak areas"),
    "results.areas_without_edge_bands": (
        "сумме площадей пиков, кроме краевых полос",
        "the sum of the areas of the peaks that are not edge bands",
    ),
    "results.basis.left_out": (
        "Краевая полоса: в проценты не входит.",
        "Edge band: left out of the percentages.",
    ),
    "results.edge_shape": ("{shape}, краевая полоса", "{shape}, edge band"),
    "results.basis.manual": (
        "Пики расставлены вручную и не подбирались, поэтому погрешности нет.",
        "Manual peaks, not fitted, so there is no uncertainty.",
    ),
    "results.basis.fit": ("Стандартная ошибка из подгонки.", "Standard error from the fit."),
    "results.basis.held_exact": (
        "Ошибка рассчитана так, будто эти значения известны точно:",
        "The error is computed as if these values were exactly known:",
    ),
    "results.basis.locked": (
        "Не подбиралось (значение зафиксировано), поэтому ошибки нет.",
        "Not fitted (the value is locked), so it has no error.",
    ),
    "results.basis.at_limit": (
        "Ошибки нет: величина зависит от значения, упёршегося в предел подгонки:",
        "No error: the quantity depends on a value that ended at a limit of the fit:",
    ),
    "results.basis.not_estimated": (
        "Ошибку оценить не удалось.",
        "The error could not be estimated.",
    ),
    "results.basis.exact": (
        "Точное значение по определению (пик один).",
        "Exact by definition (there is only one peak).",
    ),
    "results.basis.undefined": (
        "Значения нет: у одной из точек на половине высоты нет соответствия в этой "
        "единице (энергия, длина волны или волновое число ≤ 0 либо место, где формулу X "
        "нельзя обратить), или все площади равны нулю.",
        "There is no value: a half-maximum point has no counterpart in this unit (zero "
        "or negative energy, wavelength or wavenumber, or beyond where the X formula can "
        "be inverted), or all areas are zero.",
    ),
    "results.x_formula": (
        "Ось подгонки: x = {formula} (λ — длина волны в нм, E — энергия в эВ). Значения "
        "в эВ, нм и см⁻¹ получены численным обращением этой формулы.",
        "Fit axis: x = {formula} (λ is the wavelength in nm, E the energy in eV). The "
        "values in eV, nm and cm⁻¹ come from inverting this formula numerically.",
    ),
    "results.held.lock": ("пик {number}, {name} (зафиксировано)", "Peak {number} {name} (locked)"),
    "results.held.limit": (
        "пик {number}, {name} (на пределе)",
        "Peak {number} {name} (at a limit)",
    ),
    "results.parameter.center": ("центр", "center"),
    "results.parameter.height": ("высота", "height"),
    "results.parameter.fwhm": ("FWHM", "FWHM"),
    "results.parameter.lorentzian_fraction": ("доля Лоренца", "Lorentzian fraction"),
    "results.formulas_hint": (
        "Каждая кнопка копирует одну формулу. «Word» — линейный формат UnicodeMath: в Word "
        "нажмите Alt+= (на Mac: Control+=), вставьте формулу и выберите «Преобразовать → "
        "Профессиональный». Числа даны с 6 значащими цифрами.",
        "Each button copies one formula. “Word” is the UnicodeMath linear format: in Word "
        "press Alt+= (on a Mac: Control+=), paste the formula, then choose "
        "“Convert → Professional”. Numbers have 6 significant digits.",
    ),
    "results.copy.text": ("Текст", "Text"),
    "results.copy.latex": ("LaTeX", "LaTeX"),
    "results.copy.unicodemath": ("Word", "Word"),
    "results.equation.shape": ("Общая формула: {shape}", "General formula: {shape}"),
    "results.equation.voigt_faddeeva": (
        "Фойгт: w — функция Фаддеевой",
        "Voigt: w is the Faddeeva function",
    ),
    "results.equation.voigt_sigma": (
        "Фойгт: σ гауссовой части (f_G — её FWHM)",
        "Voigt: σ of the Gaussian part (f_G is its FWHM)",
    ),
    "results.equation.voigt_gamma": (
        "Фойгт: γ лоренцевой части (f_L — её FWHM)",
        "Voigt: γ of the Lorentzian part (f_L is its FWHM)",
    ),
    "results.equation.voigt_fraction": (
        "Фойгт: η — доля Лоренца",
        "Voigt: η is the Lorentzian fraction",
    ),
    "results.equation.voigt_half_maximum": (
        "Фойгт: f_G и f_L таковы, что W — полная ширина на половине высоты "
        "(находится численно)",
        "Voigt: f_G and f_L are such that W is the full width at half maximum "
        "(solved numerically)",
    ),
    "results.equation.general_sum": ("Общая формула суммы", "General formula of the sum"),
    "results.equation.peak": ("Пик {number}: {shape}", "Peak {number}: {shape}"),
    "results.equation.sum": ("Сумма всех пиков", "Sum of all peaks"),
    # Export. The files themselves are English (core/labels.py).
    "action.export_excel": ("Экспорт в Excel…", "Export to Excel…"),
    "action.export_png": ("Сохранить график PNG…", "Save figure as PNG…"),
    "dialog.export_excel.title": ("Экспорт в Excel", "Export to Excel"),
    "dialog.export_excel.filter": ("Книга Excel (*.xlsx)", "Excel workbook (*.xlsx)"),
    "dialog.export_png.title": ("Сохранить график", "Save figure"),
    "dialog.export_png.filter": ("Рисунок PNG (*.png)", "PNG image (*.png)"),
    "export.done_title": ("Файл сохранён", "File saved"),
    "export.done_body": ("Файл сохранён:\n{path}", "The file was saved:\n{path}"),
    "export.done_body_manual": (
        "Файл сохранён:\n{path}\n\nВ нём отмечено, что пики расставлены вручную: без "
        "подгонки и без погрешностей. «Подогнать» добавит погрешности.",
        "The file was saved:\n{path}\n\nIt is marked as manual peaks: not fitted, no "
        "uncertainties. “Fit” adds uncertainties.",
    ),
    # Step-by-step guide. A built step (see core/guide.py) has an instruction of one or
    # two lines saying what to click. Names of buttons are quoted as shown on screen.
    "guide.title": ("Пошаговая инструкция", "Step-by-step guide"),
    "guide.collapse": ("Свернуть", "Collapse"),
    "guide.expand": ("Развернуть", "Expand"),
    "guide.back": ("Назад", "Back"),
    "guide.next": ("Далее", "Next"),
    "guide.coming_soon": ("Скоро появится.", "Coming soon."),
    "guide.step_done": ("{step} ✓", "{step} ✓"),  # a tick after a finished step's name
    "guide.step.open": ("Открыть спектр", "Open spectrum"),
    "guide.step.range": ("Диапазон и единицы", "Range & units"),
    "guide.step.baseline": ("Базовая линия", "Baseline"),
    "guide.step.subtract": ("Вычитание", "Subtract"),
    "guide.step.add_peaks": ("Добавить пики", "Add peaks"),
    "guide.step.fit": ("Подгонка", "Fit"),
    "guide.step.check": ("Проверка", "Check"),
    "guide.step.export": ("Экспорт", "Export"),
    "guide.instruction.open": (
        "Нажмите «Открыть спектр…» на панели инструментов и выберите файл: PerkinElmer, "
        "текст в два столбца или Excel.",
        "Click “Open spectrum…” in the toolbar and choose a file: PerkinElmer, "
        "two-column text or Excel.",
    ),
    "guide.instruction.range": (
        "Выберите «Энергия, эВ», «Длина волны, нм» или «Волновое число, см⁻¹». При "
        "желании сузьте диапазон пунктирными линиями на графике и нажмите «Далее».",
        "Choose “Energy, eV”, “Wavelength, nm” or “Wavenumber, cm⁻¹”. If you like, "
        "narrow the range with the dashed lines on the plot, then press “Next”.",
    ),
    "guide.instruction.baseline": (
        "Включите «Править базовую линию» и щёлкните по графику там, где нет полос: "
        "нужно не меньше двух точек. Затем нажмите «Далее».",
        "Turn on “Edit baseline” and click the plot where there are no bands: at least "
        "two anchors. Then press “Next”.",
    ),
    "guide.instruction.subtract": (
        "Нажмите «Вычесть» на панели «Базовая линия».",
        "Press “Subtract” in the “Baseline” panel.",
    ),
    "guide.instruction.add_peaks": (
        "Включите «Править пики» и дважды щёлкните по каждой полосе (или нажмите "
        "«Предложить пики» и примите нужные). Тяните вершину пика или боковой квадрат "
        "(ширина). Затем нажмите «Далее».",
        "Turn on “Edit peaks” and double-click each band (or press “Suggest peaks” and "
        "accept those you want). Drag a peak’s top, or a side square for its width. Then "
        "press “Next”.",
    ),
    "guide.instruction.fit": (
        "Нажмите «Подогнать»: появятся погрешности (после правок — ещё раз). Без подгонки "
        "нажмите «Далее»: ручные пики тоже можно проверить и экспортировать.",
        "Press “Fit” to get uncertainties (again after any change). Without it, press "
        "“Next”: manual peaks can be checked and exported too.",
    ),
    "guide.instruction.check": (
        "Проверьте R² (есть в окне «Результаты»), остаток (ровный шум около нуля) и ⚠ в "
        "таблице пиков. Если что-то не так, поправьте пики. «Подогнать» добавит "
        "погрешности.",
        "Check R² (shown in “Results”), the residual (even noise around zero) and any ⚠ "
        "in the peak table. If something is off, adjust the peaks. “Fit” adds "
        "uncertainties.",
    ),
    "guide.instruction.export": (
        "На панели «Пики» нажмите «Экспорт в Excel…» (все данные и таблицы) и "
        "«Сохранить график PNG…» (рисунок); они есть и в меню «Файл». «Подогнать» "
        "добавит в файлы погрешности.",
        "In the “Peaks” panel, press “Export to Excel…” (all data and tables) and "
        "“Save figure as PNG…” (the plot); both are in the “File” menu too. “Fit” adds "
        "uncertainties to the files.",
    ),
    # The guided tour (gui/tour.py). Names of buttons and menu items are quoted as shown
    # on screen (tested).
    "action.tour": ("Тур по программе", "Tour"),
    "tour.progress": ("Шаг {number} из {total}", "Step {number} of {total}"),
    "tour.back": ("Назад", "Back"),
    "tour.next": ("Далее", "Next"),
    "tour.skip": ("Пропустить тур", "Skip tour"),
    "tour.done": ("Готово", "Done"),
    "tour.open.title": ("Открыть спектр", "Open a spectrum"),
    "tour.open.text": (
        "«Открыть спектр…» читает экспорт PerkinElmer UV WinLab, текст в два столбца и "
        "Excel. Тур покажет части окна в том порядке, в котором они нужны в работе.",
        "“Open spectrum…” reads a PerkinElmer UV WinLab export, two-column text or "
        "Excel. This tour shows the parts of the window in the order you use them.",
    ),
    "tour.range.title": ("Ось и диапазон", "Axis and range"),
    "tour.range.text": (
        "Выберите ось: «Энергия, эВ», «Длина волны, нм» или «Волновое число, см⁻¹». На "
        "панели «Диапазон и данные» задаются рабочий диапазон и порог насыщения. Ось "
        "выбирайте до пиков: её смена удаляет их.",
        "Choose the axis: “Energy, eV”, “Wavelength, nm” or “Wavenumber, cm⁻¹”. The "
        "panel “Range and data” sets the working range and the saturation threshold. "
        "Choose the axis before the peaks: changing it removes them.",
    ),
    "tour.baseline.title": ("Базовая линия", "Baseline"),
    "tour.baseline.text": (
        "Включите «Править базовую линию» и щёлкайте по графику там, где нет поглощения: "
        "так ставятся опорные точки. Штриховой участок линии — она там лишь держится на "
        "одном уровне. Про край у 200 нм прочитайте в руководстве.",
        "Turn on “Edit baseline” and click the plot where there is no absorption: this "
        "adds anchors. A dashed part of the line is only held level there. For the "
        "200 nm end, read the user guide.",
    ),
    "tour.subtract.title": ("Вычитание", "Subtract"),
    "tour.subtract.text": (
        "Нажмите «Вычесть». Базовая линия должна идти под спектром, а разность там, где "
        "нет поглощения, — быть ровной и около нуля. Изменили точки — нажмите снова.",
        "Press “Subtract”. The baseline should run under the spectrum, and the result "
        "should be flat, near zero, where there is no absorption. After a change of the "
        "anchors, press it again.",
    ),
    "tour.add_peaks.title": ("Пики", "Peaks"),
    "tour.add_peaks.text": (
        "Включите «Править пики» и дважды щёлкните по каждой полосе. «Предложить пики» "
        "только подсказывает места: пик появится, когда вы примете предложение (✓).",
        "Turn on “Edit peaks” and double-click each band. “Suggest peaks” only proposes "
        "places: a peak appears when you accept a suggestion (✓).",
    ),
    "tour.fit.title": ("Подгонка", "Fit"),
    "tour.fit.text": (
        "«Подогнать» уточняет все незафиксированные значения и даёт погрешности. После "
        "любых изменений нажмите ещё раз.",
        "“Fit” refines every value that is not locked and gives uncertainties. Press it "
        "again after any change.",
    ),
    "tour.check.title": ("Проверка", "Check"),
    "tour.check.text": (
        "Когда есть пики, под спектром появляются остаток с R² и таблица пиков; ⚠ в "
        "ней — значение упёрлось в предел. Хороший остаток — шум около нуля, без волн.",
        "Once there are peaks, the residual with R² and the table of peaks appear under "
        "the spectrum; ⚠ in the table marks a value that ended at a limit. A good "
        "residual is noise around zero, without waves.",
    ),
    "tour.export.title": ("Результаты и экспорт", "Results and export"),
    "tour.export.text": (
        "«Результаты»: таблица, скорректированный R², значки при погрешностях (†, ‡, *, "
        "§) и формулы. «Экспорт в Excel…» и «Сохранить график PNG…» сохраняют их в файлы.",
        "“Results” shows the table, adjusted R², the marks on the uncertainties (†, ‡, "
        "*, §) and the formulas. “Export to Excel…” and “Save figure as PNG…” save them "
        "to files.",
    ),
    "tour.project.title": ("Проект", "Project files"),
    "tour.project.text": (
        "Меню «Файл» (на Mac — вверху экрана): «Сохранить проект» кладёт спектр и всю "
        "работу в один файл .specdecon, «Открыть проект…» возвращает их.",
        "In the “File” menu (on a Mac, at the top of the screen), “Save project” keeps "
        "the spectrum and all your work in one .specdecon file, and “Open project…” "
        "brings them back.",
    ),
    "tour.template.title": ("Шаблоны и серии", "Templates and batches"),
    "tour.template.text": (
        "Там же: «Сохранить шаблон…», «Применить шаблон…», «Пакетная обработка…» и "
        "«Собрать сводку из проектов…». Тур и руководство всегда есть в меню «Справка»: "
        "«Тур по программе» и «Руководство пользователя».",
        "In the same menu: “Save template…”, “Apply template…”, “Batch…” and “Build "
        "summary from projects…”. The tour and the manual stay in the “Help” menu: "
        "“Tour” and “User guide”.",
    ),
    # The user guide (gui/guide_window.py).
    "action.user_guide": ("Руководство пользователя", "User guide"),
    "manual.title": ("Руководство пользователя", "User guide"),
    "manual.back": ("Назад", "Back"),
    "manual.contents": ("Содержание", "Contents"),
    "manual.close": ("Закрыть", "Close"),
    "unit.eV": ("эВ", "eV"),
    "unit.nm": ("нм", "nm"),
    "unit.cm-1": ("см⁻¹", "cm⁻¹"),
    # Errors
    "error.input.not_a_number": ("Введите число.", "Enter a number."),
    "error.input.range_order": (
        "Нижняя граница диапазона должна быть меньше верхней.",
        "The lower bound of the range must be below the upper bound.",
    ),
    "error.input.range_too_few_points": (
        "В этом диапазоне меньше двух точек спектра.",
        "This range holds fewer than two points of the spectrum.",
    ),
    "error.input.anchor_same_x": (
        "В этом месте по x уже есть опорная точка.",
        "There is already an anchor at this x.",
    ),
    "error.input.anchor_no_y": (
        "Здесь формула Y не имеет значения, поэтому точку нельзя привязать к спектру.",
        "The Y formula has no value here, so the anchor cannot snap to the spectrum.",
    ),
    "error.input.background_too_few_anchors": (
        "Для этого фона нужно не меньше {needed} опорных точек, а сейчас их {found}. "
        "Добавьте точки там, где нет поглощения.",
        "This background needs at least {needed} anchors, and there are {found}. Add "
        "anchors where there is no absorption.",
    ),
    "error.input.background_no_y": (
        "У одной из опорных точек формула Y не даёт значения, поэтому фон не подогнать.",
        "At one of the anchors the Y formula has no value, so no background can be "
        "fitted.",
    ),
    "error.input.background_not_rising": (
        "Фон такого вида, растущий к коротким волнам, не описывает спектр в опорных "
        "точках. Попробуйте другую модель, уберите константу c или переставьте точки.",
        "No background of this form that rises towards short wavelengths describes the "
        "spectrum at the anchors. Try the other model, leave out the constant c, or "
        "move the anchors.",
    ),
    "error.input.background_not_determined": (
        "Подъём фона виден только в одной крайней точке, поэтому его не определить. "
        "Добавьте опорные точки там, где спектр уже растёт.",
        "Only the outermost anchor sees the background rise, so the rise cannot be "
        "determined. Add anchors where it has begun.",
    ),
    "error.input.baseline_too_few_anchors": (
        "Чтобы вычесть базовую линию, поставьте хотя бы две опорные точки.",
        "Place at least two anchors before subtracting the baseline.",
    ),
    "error.input.center_outside_data": (
        "Центр должен лежать в пределах данных: от {low} до {high}.",
        "The center must lie within the data: from {low} to {high}.",
    ),
    "error.input.center_beyond_margin": (
        "Центр краевой полосы должен лежать между {low} и {high}: в пределах данных или "
        "за их коротковолновым краем не дальше запаса.",
        "The center of an edge band must lie between {low} and {high}: within the data, "
        "or beyond their short-wavelength end by no more than its margin.",
    ),
    "error.input.edge_margin_not_positive": (
        "Запас краевой полосы должен быть больше нуля.",
        "The margin of an edge band must be above zero.",
    ),
    "error.input.edge_fwhm_too_small": (
        "Предел FWHM краевой полосы слишком мал: на оси подгонки он должен быть шире "
        "наименьшей допустимой ширины пика.",
        "The FWHM limit of the edge band is too small: on the fit axis it must be wider "
        "than the narrowest peak allowed.",
    ),
    "error.input.edge_fwhm_too_large": (
        "FWHM этой краевой полосы может быть не больше {high}. Предел можно изменить в "
        "последнем столбце таблицы пиков.",
        "The FWHM of this edge band can be at most {high}. You can change the limit in "
        "the last column of the peak table.",
    ),
    "error.input.height_negative": (
        "Высота пика не может быть отрицательной.",
        "The height of a peak cannot be negative.",
    ),
    "error.input.fwhm_too_small": (
        "Ширина (FWHM) не может быть меньше {low} — это наибольшее расстояние между "
        "соседними точками спектра в рабочем диапазоне.",
        "The width (FWHM) cannot be below {low}, the widest spacing between "
        "neighbouring points of the spectrum in the working range.",
    ),
    "error.input.axis_label_too_long": (
        "Название и единица оси — не длиннее {limit} символов.",
        "The name and the unit of the axis can have at most {limit} characters each.",
    ),
    "error.input.fraction_out_of_bounds": (
        "Доля Лоренца — это число от 0 до 1.",
        "The Lorentzian fraction is a number from 0 to 1.",
    ),
    "error.input.no_lamp_step": (
        "Нет явной ступеньки на смене лампы: исправлять нечего.",
        "There is no clear lamp-change step to correct.",
    ),
    "error.input.suggestion_window_not_allowed": (
        "Окно сглаживания — это нечётное число точек, не меньше {low}.",
        "The smoothing window is an odd number of points, at least {low}.",
    ),
    "error.input.no_y_values": (
        "Формула Y не имеет значения ни в одной точке этого спектра, поэтому пик добавить "
        "нельзя. Измените формулу Y или очистите её поле, чтобы вернуться к Y = A.",
        "The Y formula has no value at any point of this spectrum, so no peak can be "
        "added. Change the Y formula, or clear its field to go back to Y = A.",
    ),
    "error.formula.syntax": (
        "Формула записана с ошибкой. Проверьте скобки и знаки действий "
        "(умножение пишется как *, например 2*A).",
        "The formula has a mistake. Check the brackets and operators "
        "(multiplication is written as *, for example 2*A).",
    ),
    "error.formula.too_long": (
        "Формула длиннее {limit} символов.",
        "The formula is longer than {limit} characters.",
    ),
    "error.formula.unknown_name": (
        "Неизвестное имя «{name}». Доступны переменные {variables} и число pi. "
        "Буквы A и E набираются латиницей.",
        "Unknown name “{name}”. The variables here are {variables}, plus the number pi. "
        "A and E must be Latin letters.",
    ),
    "error.formula.unknown_function": (
        "Неизвестная функция «{name}». Доступны: abs, sqrt, exp, ln, log, log10, log2, "
        "sin, cos, tan, asin, acos, atan, sinh, cosh, tanh.",
        "Unknown function “{name}”. Available: abs, sqrt, exp, ln, log, log10, log2, "
        "sin, cos, tan, asin, acos, atan, sinh, cosh, tanh.",
    ),
    "error.formula.argument_count": (
        "Функция «{name}» принимает ровно один аргумент.",
        "The function “{name}” takes exactly one argument.",
    ),
    "error.formula.comma": (
        "Запятая в формуле не допускается. Дробную часть отделяйте точкой: 2.303.",
        "A comma is not allowed in the formula. Use a decimal point: 2.303.",
    ),
    "error.formula.not_allowed": (
        "Это в формуле не разрешено: «{part}». Можно использовать только числа, "
        "переменные {variables}, действия + − * / ^, скобки и математические функции.",
        "This is not allowed in a formula: “{part}”. Only numbers, the variables "
        "{variables}, the operators + − * / ^, brackets and math functions can be used.",
    ),
    "error.formula.no_values": (
        "Формула не имеет значения ни в одной точке этого спектра "
        "(например, логарифм отрицательного числа или деление на ноль).",
        "The formula has no value at any point of this spectrum "
        "(for example, a logarithm of a negative number, or division by zero).",
    ),
    "error.formula.x_not_finite": (
        "Формула X должна давать конечное значение везде на спектре, а где-то она его не "
        "даёт (деление на ноль, логарифм отрицательного числа, слишком большое число). "
        "Ось осталась прежней.",
        "The X formula must give a finite value everywhere on the spectrum, and somewhere "
        "it does not (division by zero, logarithm of a negative number, a number too "
        "large). The axis was not changed.",
    ),
    "error.formula.x_not_monotonic": (
        "Формула X должна на всём спектре только расти или только убывать, иначе одному "
        "значению x отвечали бы разные длины волн. Ось осталась прежней.",
        "The X formula must only rise or only fall over the whole spectrum; otherwise "
        "one x would belong to several wavelengths. The axis was not changed.",
    ),
    "error.fit.title": ("Подгонка не удалась", "The fit failed"),
    "error.fit.body": (
        "{reason}\n\nПики остались такими, какими были до подгонки.",
        "{reason}\n\nYour peaks are left as they were before the fit.",
    ),
    "error.fit.no_peaks": ("Сначала добавьте хотя бы один пик.", "Add at least one peak first."),
    "error.fit.all_locked": (
        "Все параметры всех пиков зафиксированы, подбирать нечего. Снимите хотя бы "
        "один замок в таблице пиков.",
        "Every parameter of every peak is locked, so there is nothing to fit. Remove at "
        "least one lock in the peak table.",
    ),
    "error.fit.too_few_points": (
        "Точек, пригодных для подгонки, слишком мало: {points}, а подбираемых параметров "
        "{parameters}. Расширьте рабочий диапазон, проверьте порог насыщения или удалите "
        "лишние пики.",
        "Too few points can be used: {points}, while there are {parameters} parameters to "
        "find. Widen the working range, check the saturation threshold or delete peaks "
        "you do not need.",
    ),
    "error.fit.peak_outside_range": (
        "Центр лежит вне рабочего диапазона (у краевой полосы — и вне её запаса) у пиков "
        "с номерами: {peaks}. Перетащите их внутрь, удалите или расширьте диапазон.",
        "These peaks have their center outside the working range (for an edge band, also "
        "outside its margin): {peaks}. Drag them back in, delete them or widen the range.",
    ),
    "error.fit.not_converged": (
        "Подгонка не сошлась: она остановилась, не найдя наилучших значений. Поставьте "
        "пики ближе к полосам (или удалите лишние) и попробуйте снова.",
        "The fit did not converge: it stopped before finding the best values. Move the "
        "peaks closer to the bands (or delete extra ones) and try again.",
    ),
    "error.fit.calculation": (
        "Для этих данных и пиков расчёт не получается. Проверьте формулу Y "
        "и начальное положение пиков.",
        "The fit cannot be calculated for these data and peaks. Check the Y formula "
        "and where the peaks start.",
    ),
    "error.export.title": ("Не удалось сохранить файл", "Cannot save the file"),
    "error.export.no_peaks": (
        "Пиков нет, поэтому экспортировать нечего. Добавьте пик и повторите экспорт.",
        "There are no peaks, so there is nothing to export. Add a peak and export again.",
    ),
    "error.export.cannot_write": (
        "Файл не сохранён: {system_message}\n\nЕсли этот файл открыт в Excel или другой "
        "программе, закройте его или выберите другое имя или папку.",
        "The file was not saved: {system_message}\n\nIf this file is open in Excel or "
        "another program, close it, or choose another name or folder.",
    ),
    "error.export.cannot_draw": (
        "Рисунок не сохранён: значения пиков слишком велики, чтобы их нарисовать. "
        "Проверьте высоту и ширину пиков.",
        "The figure was not saved: the peak values are too large to draw. "
        "Check the peaks' heights and widths.",
    ),
    "error.save_project.title": ("Не удалось сохранить проект", "Cannot save the project"),
    "error.project.cannot_open": (
        "Не получается прочитать файл с диска: {system_message}",
        "The file cannot be read from disk: {system_message}",
    ),
    "error.project.not_project": (
        "Это не файл проекта SpecDecon (.specdecon).",
        "This is not a SpecDecon project file (.specdecon).",
    ),
    "error.project.damaged": (
        "Файл проекта повреждён или неполный, либо это не проект SpecDecon. "
        "Спектр открывается через «Открыть спектр…».",
        "The project file is damaged or incomplete, or it is not a SpecDecon project. "
        "To open a spectrum, use “Open spectrum…”.",
    ),
    "error.project.newer_version": (
        "Проект сохранён более новой версией SpecDecon (формат проекта {version}, а эта "
        "программа читает формат {supported}). Чтобы открыть его, установите новую версию "
        "SpecDecon.",
        "The project was saved by a newer version of SpecDecon (project format {version}; "
        "this program reads format {supported}). Install the latest SpecDecon to open it.",
    ),
    "error.project.cannot_write": (
        "Проект не сохранён: {system_message}\n\nВыберите другое имя или папку: "
        "«Сохранить проект как…».",
        "The project was not saved: {system_message}\n\nChoose another name or folder "
        "with “Save project as…”.",
    ),
    "error.template.cannot_open": (
        "Не получается прочитать файл с диска: {system_message}",
        "The file cannot be read from disk: {system_message}",
    ),
    "error.template.not_template": (
        "Это не шаблон SpecDecon (.specdecon-template). Проект открывается через "
        "«Открыть проект…», а спектр — через «Открыть спектр…».",
        "This is not a SpecDecon template (.specdecon-template). A project opens with "
        "“Open project…”, and a spectrum with “Open spectrum…”.",
    ),
    "error.template.damaged": (
        "Файл шаблона повреждён или неполный, либо это не шаблон SpecDecon.",
        "The template file is damaged or incomplete, or it is not a SpecDecon "
        "template.",
    ),
    "error.template.newer_version": (
        "Шаблон сохранён более новой версией SpecDecon (формат шаблона {version}, а эта "
        "программа читает формат {supported}). Установите новую версию SpecDecon.",
        "The template was saved by a newer version of SpecDecon (template format "
        "{version}; this program reads format {supported}). Install a newer version of "
        "SpecDecon.",
    ),
    "error.template.cannot_write": (
        "Шаблон не сохранён: {system_message}\n\nВыберите другое имя или папку.",
        "The template was not saved: {system_message}\n\nChoose another name or "
        "folder.",
    ),
    "error.template.no_peaks": (
        "В шаблоне должны быть пики: сначала добавьте хотя бы один.",
        "A template needs peaks: add at least one first.",
    ),
    "error.template.y_formula_no_values": (
        "Формула Y из шаблона ({formula}) не имеет значения ни в одной точке этого "
        "спектра.",
        "The template’s Y formula ({formula}) has no value at any point of this "
        "spectrum.",
    ),
    "error.template.x_formula_unusable": (
        "Формула X из шаблона ({formula}) не может быть осью для этого спектра: она "
        "должна давать конечное значение везде и только расти или только убывать.",
        "The template’s X formula ({formula}) cannot be an axis on this spectrum: it "
        "must give a finite value everywhere and only rise or only fall.",
    ),
    "error.template.range_outside_data": (
        "Рабочий диапазон шаблона выходит за пределы данных этого спектра (от {low} до "
        "{high} нм).",
        "The template’s working range reaches beyond the data of this spectrum "
        "({low} to {high} nm).",
    ),
    "error.template.range_too_few_points": (
        "В рабочем диапазоне шаблона меньше двух точек этого спектра.",
        "The template’s working range holds fewer than two points of this spectrum.",
    ),
    "error.template.peak_outside_data": (
        "Центры пиков шаблона с номерами {peaks} лежат вне данных этого спектра (от "
        "{low} до {high} нм).",
        "The centers of the template’s peaks number {peaks} lie outside the data of "
        "this spectrum ({low} to {high} nm).",
    ),
    "error.template.too_few_anchors": (
        "Из опорных точек шаблона ({total}) в пределы данных этого спектра (от {low} до "
        "{high} нм) попадает только {inside}, а для базовой линии нужны две. Можно "
        "применить только пики.",
        "Only {inside} of the template’s {total} anchors lie within the data of this "
        "spectrum ({low} to {high} nm), and a baseline needs two. You can apply the "
        "peaks only.",
    ),
    "error.template.anchor_no_y": (
        "Формула Y не имеет значения там, где должна стоять опорная точка шаблона. "
        "Можно применить только пики.",
        "The Y formula has no value where an anchor of the template goes. You can apply "
        "the peaks only.",
    ),
    "error.template.background_not_fitted": (
        "Базовая линия шаблона — гладкий фон, и подогнать его к этому спектру в точках "
        "шаблона не получается: в пределы данных (от {low} до {high} нм) попадает "
        "{inside} из {total} точек, а нужно не меньше {needed}, и спектр в них должен "
        "расти к коротким волнам. Можно применить только пики.",
        "The template's baseline is a smooth background, and it cannot be fitted to this "
        "spectrum at the template's anchors: {inside} of the {total} anchors lie within "
        "the data ({low} to {high} nm), at least {needed} are needed, and the spectrum "
        "must rise towards short wavelengths at them. You can apply the peaks only.",
    ),
    "error.template.y_formula_differs": (
        "Ваша базовая линия построена для формулы Y «{current}», а в шаблоне формула "
        "«{formula}», поэтому оставить базовую линию нельзя. Выберите «Базовая линия и "
        "пики» (если она есть в шаблоне) или сначала удалите свои опорные точки.",
        "Your baseline was drawn for the Y formula “{current}”, but the template uses "
        "“{formula}”, so the baseline cannot be kept. Choose “Baseline and peaks” (if "
        "the template has a baseline), or delete your anchors first.",
    ),
    "error.apply_template.title": (
        "Не удалось применить шаблон",
        "Cannot apply the template",
    ),
    "error.apply_template.body": (
        "Шаблон «{file}» не применён, ничего не изменено.\n\n{reason}",
        "The template “{file}” was not applied, and nothing was changed.\n\n{reason}",
    ),
    "error.save_template.title": ("Не удалось сохранить шаблон", "Cannot save the template"),
    # The batch: what a row says, in the dialog and (in English) in the summary workbook.
    "batch.status.fitted": ("подогнан", "fitted"),
    "batch.status.manual": ("вручную", "manual"),
    "batch.status.failed": ("ошибка: {reason}", "failed: {reason}"),
    "batch.failure.read": (
        "Файл не открывается. {reason}",
        "The file cannot be opened. {reason}",
    ),
    "batch.failure.template": (
        "Шаблон не применяется. {reason}",
        "The template cannot be applied. {reason}",
    ),
    "batch.failure.fit": ("Подгонка не удалась. {reason}", "Fit failed. {reason}"),
    "batch.note.lamp_step_none": (
        "Исправление ступеньки не сделано: ступенька на смене лампы не выделяется на "
        "фоне шума.",
        "Lamp-step correction not made: no step at the lamp change stands out from the "
        "noise.",
    ),
    "batch.note.lamp_step_saturated": (
        "Исправление ступеньки не сделано: ступеньку не измерить, данные у смены лампы "
        "насыщены.",
        "Lamp-step correction not made: the step cannot be measured, as the data at the "
        "lamp change are saturated.",
    ),
    "batch.note.lamp_step_too_noisy": (
        "Исправление ступеньки не сделано: ступеньку не измерить, данные у смены лампы "
        "слишком шумные.",
        "Lamp-step correction not made: the step cannot be measured, as the data at the "
        "lamp change are too noisy.",
    ),
    "batch.note.lamp_step_too_few_points": (
        "Исправление ступеньки не сделано: ступеньку не измерить, у смены лампы слишком "
        "мало точек.",
        "Lamp-step correction not made: the step cannot be measured, as there are too "
        "few points beside the lamp change.",
    ),
    "batch.note.lamp_step_no_lamp_change": (
        "Исправление ступеньки не сделано: в файле не указана длина волны смены лампы.",
        "Lamp-step correction not made: the file names no lamp-change wavelength.",
    ),
    # {peaks} are names of the summary's columns, which are English.
    "batch.note.edge_bands_left_out": (
        "Краевая полоса, не входит в «Area (%)»: {peaks}.",
        "Edge band, left out of Area (%): {peaks}.",
    ),
    "batch.note.edge_bands_counted": (
        "Краевая полоса, входит в «Area (%)»: {peaks}.",
        "Edge band, counted in Area (%): {peaks}.",
    ),
    "batch.note.saturated": (
        "Пропущено насыщенных точек: {count}.",
        "{count} saturated points left out.",
    ),
    "batch.note.anchors_skipped": (
        "Опорные точки за пределами данных пропущены: {count}.",
        "Baseline anchors outside the data, left out: {count}.",
    ),
    "batch.note.baseline_above": (
        "Базовая линия идёт выше спектра: {places} {unit}.",
        "The baseline runs above the spectrum at {places} {unit}.",
    ),
    "batch.note.fit_not_restored": (
        "Подгонка из проекта не соответствует его пикам и данным: нажмите «Подогнать».",
        "The fit saved in the project does not match its peaks and data: press Fit.",
    ),
    "batch.note.fit_out_of_date": (
        "Изменено после последней подгонки: нажмите «Подогнать».",
        "Changed after the last fit: press Fit.",
    ),
    "batch.note.no_peaks": ("В проекте нет пиков.", "The project has no peaks."),
    "batch.note.no_template": (
        "В проекте нет номеров пиков из шаблона: пики пронумерованы по порядку в самом "
        "проекте.",
        "The project has no template peak numbers: its peaks are numbered in their own "
        "order.",
    ),
    "batch.note.missing_peaks": (
        "Удалены пики шаблона: {peaks}.",
        "Template peaks deleted: {peaks}.",
    ),
    "batch.note.added_peaks": (
        "Пики, добавленные вручную (столбцы «Added peak»): {count}.",
        "Peaks added by hand, in the “Added peak” columns: {count}.",
    ),
    "batch.note.other_band": (
        "Проверьте пики {peaks}: по энергии каждый ближе к тому месту, где в других "
        "спектрах стоит пик с другим номером. Возможно, в этих столбцах другие полосы, "
        "чем в остальных строках.",
        "Check peaks {peaks}: each lies nearer in energy to where another peak number "
        "lies in the other spectra, so these columns may hold other bands than in the "
        "other rows.",
    ),
    "batch.note.kept_project": (
        "Заново не обрабатывался: оставлен проект, уже бывший в папке.",
        "Not processed again: the project already in the folder was kept.",
    ),
    "batch.note.kept_file": (
        "Файл «{file}» уже был в папке и оставлен.",
        "“{file}” was already in the folder and was kept.",
    ),
    "batch.note.export_failed": (
        "Файл «{file}» не сохранён. {reason}",
        "“{file}” was not saved. {reason}",
    ),
    "batch.note.unfitted_project": (
        "Сохранён проект с пиками шаблона без подгонки: откройте его и поправьте вручную.",
        "A project with the template’s peaks, not fitted, was saved: open it to correct "
        "it by hand.",
    ),
    "batch.note.old_files": (
        "В папке остались прежние файлы, не из этого запуска: {files}.",
        "Files from before, not from this batch, are still in the folder: {files}.",
    ),
    "error.batch.same_name": (
        "У другого спектра этого набора ({other}) такое же имя, и их файлы совпали бы. "
        "Обработайте этот спектр отдельно, в другую папку.",
        "Another spectrum of this batch ({other}) has the same name, so their files "
        "would have the same names. Process this one separately, into another folder.",
    ),
    "error.batch.unexpected": (
        "Непредвиденная ошибка: {message}",
        "Unexpected error: {message}",
    ),
    "error.export.no_projects": (
        "В этой папке нет проектов SpecDecon (.specdecon).",
        "There are no SpecDecon projects (.specdecon) in this folder.",
    ),
    "error.open.title": ("Не удалось открыть файл", "Cannot open the file"),
    "error.open.body": (
        "Файл «{file}» не открыт.\n\n{reason}",
        "The file “{file}” was not opened.\n\n{reason}",
    ),
    "error.read.cannot_open": (
        "Не получается прочитать файл с диска: {system_message}",
        "The file cannot be read from disk: {system_message}",
    ),
    "error.read.not_perkinelmer": (
        "Это не спектр в формате PerkinElmer UV WinLab ASCII (такой файл начинается с "
        "«PE UV»). Другие спектры открываются из текста в два столбца (.txt, .csv, .dat, "
        ".asc, .tsv, .prn, .xy) или из Excel (.xlsx); формат определяется по расширению.",
        "This is not a PerkinElmer UV WinLab ASCII spectrum (such a file starts with "
        "“PE UV”). Other spectra are opened from two-column text (.txt, .csv, .dat, "
        ".asc, .tsv, .prn, .xy) or Excel (.xlsx) files; the extension tells which.",
    ),
    "error.read.no_data_marker": (
        "В файле нет раздела с данными (строки «#DATA»). Возможно, он повреждён.",
        "The file has no data section (a “#DATA” line). It may be damaged.",
    ),
    "error.read.no_data": (
        "После строки «#DATA» нет ни одной точки спектра.",
        "There are no data points after the “#DATA” line.",
    ),
    "error.read.bad_data_line": (
        "Строка {line} повреждена: в ней должны быть два числа, разделённые табуляцией.",
        "Line {line} is damaged: it must hold two numbers separated by a tab.",
    ),
    "error.read.incomplete_data": (
        "Файл неполный: в заголовке указано точек: {expected}, а найдено: {found}.",
        "The file is incomplete: the header announces {expected} points, but {found} were found.",
    ),
    "error.read.unsupported_units": (
        "Нужны длина волны в нм и поглощение A, а в файле: x — {x_unit}, y — {y_unit}.",
        "Wavelength in nm and absorbance A are required, but the file has x: {x_unit}, "
        "y: {y_unit}.",
    ),
    "error.read.invalid_wavelengths": (
        "Длины волн в файле повторяются или не больше нуля.",
        "The file has repeated wavelengths, or wavelengths that are not above zero.",
    ),
    # Two-column text and Excel. {row} is a line of a text file or a row of a sheet.
    "error.read.no_numeric_data": (
        "В файле не найдено данных: нужны два столбца чисел (X и поглощение) или экспорт "
        "PerkinElmer UV WinLab ASCII. В Excel читается только первый лист.",
        "No data was found in the file: two columns of numbers (X and absorbance) or a "
        "PerkinElmer UV WinLab ASCII export are needed. Of an Excel file only the first "
        "sheet is read.",
    ),
    "error.read.one_column": (
        "В файле только один столбец чисел. Нужны два: X и поглощение.",
        "The file has only one column of numbers. Two are needed: X and absorbance.",
    ),
    "error.read.too_many_columns": (
        "В строке {row} чисел: {count}, а нужно два: X и поглощение. Оставьте в файле "
        "только эти два столбца. Если запятая — десятичный знак, столбцы разделяйте "
        "точкой с запятой или табуляцией.",
        "Row {row} holds {count} numbers, but two are needed: X and absorbance. Keep only "
        "these two columns. If the comma is the decimal mark, separate the columns with "
        "semicolons or tabs.",
    ),
    "error.read.bad_row": (
        "Строка {row}: после начала данных в каждой строке должны быть два числа (X и "
        "поглощение) с тем же разделителем, что и выше.",
        "Row {row}: once the data have started, every row must hold two numbers (X and "
        "absorbance), separated like the ones above.",
    ),
    "error.read.ambiguous_comma": (
        "Непонятно, что значат запятые: разделяют столбцы или это десятичный знак "
        "(«350,5» — одно число или два?). Сохраните файл с десятичной точкой или "
        "разделите столбцы точкой с запятой или табуляцией.",
        "It is unclear whether the commas separate the columns or are decimal marks (is "
        "“350,5” one number or two?). Save the file with decimal points, or separate the "
        "columns with semicolons or tabs.",
    ),
    "error.read.mixed_decimal_marks": (
        "В строке {row} другой десятичный знак: в файле встречаются и точки, и запятые. "
        "Возможно, одна из них отделяет тысячи. Оставьте один десятичный знак и уберите "
        "разделители тысяч.",
        "Row {row} uses another decimal mark: the file has both points and commas. One of "
        "them may be separating thousands. Use one decimal mark and no thousands "
        "separators.",
    ),
    "error.read.x_not_positive": (
        "Строка {row}: значение X должно быть больше нуля.",
        "Row {row}: the X value must be above zero.",
    ),
    "error.read.x_duplicated": (
        "Строка {row}: значение X = {x} повторяется. У каждой точки должен быть свой X.",
        "Row {row}: the X value {x} is repeated. Every point needs its own X.",
    ),
    "error.read.x_not_monotonic": (
        "Строка {row}: значения X меняют направление. Они должны только возрастать или "
        "только убывать. Возможно, в файле несколько спектров подряд.",
        "Row {row}: the X values change direction. They must only increase or only "
        "decrease. The file may hold several spectra one after another.",
    ),
    "error.read.too_few_points": (
        "Слишком мало точек: найдено {found}, а нужно не меньше {needed}.",
        "Too few points: {found} were found, and at least {needed} are needed.",
    ),
    "error.read.not_xlsx": (
        "Не получается прочитать это как книгу Excel (.xlsx). Возможно, файл повреждён, "
        "защищён паролем или это файл другого формата с расширением .xlsx. Откройте его "
        "в Excel и сохраните заново как «Книга Excel (.xlsx)».",
        "This cannot be read as an Excel workbook (.xlsx). It may be damaged, protected "
        "by a password, or a file of another kind named .xlsx. Open it in Excel and save "
        "it again as “Excel Workbook (.xlsx)”.",
    ),
    "error.read.bad_cell": (
        "Ячейка {cell}: здесь должно быть число. После начала данных в обоих столбцах (X "
        "и поглощение) каждой строки должны быть числа.",
        "Cell {cell}: a number is needed here. Once the data have started, both columns "
        "(X and absorbance) of every row must hold numbers.",
    ),
    "error.read.number_as_text": (
        "Ячейка {cell}: число сохранено как текст. Преобразуйте такие ячейки в числа в "
        "Excel и сохраните файл.",
        "Cell {cell}: the number is stored as text. Convert such cells to numbers in "
        "Excel and save the file.",
    ),
    "error.read.formula_not_calculated": (
        "Ячейка {cell}: в ней формула без сохранённого результата, поэтому значение "
        "неизвестно. Откройте файл в Excel и сохраните его заново: вместе с формулами "
        "сохранятся их значения.",
        "Cell {cell}: it holds a formula without a saved result, so its value is unknown. "
        "Open the file in Excel and save it again; Excel then stores the values with the "
        "formulas.",
    ),
    "error.read.x_unit_unclear": (
        "Значения X от {low} до {high} могут быть не длинами волн в нм: нужно указать "
        "единицу (нм, эВ или см⁻¹).",
        "The X values from {low} to {high} may be something other than wavelengths in "
        "nm: the unit (nm, eV or cm⁻¹) must be given.",
    ),
}


class Translator:
    """Looks strings up in the current language: ``tr("menu.file")``."""

    def __init__(self, language: Language = Language.RU) -> None:
        self._language = Language(language)

    @property
    def language(self) -> Language:
        return self._language

    def set_language(self, language: Language) -> None:
        self._language = Language(language)

    def __call__(self, key: str, /, **values: object) -> str:
        russian, english = STRINGS[key]
        text = russian if self._language is Language.RU else english
        return text.format(**values) if values else text

# Как скачать и открыть SpecDecon / How to download and open SpecDecon

[Русский](#по-русски) · [English](#in-english)

---

## По-русски

Python и другие программы устанавливать не нужно.

### Где взять

Готовые файлы лежат на странице [Releases](https://github.com/aruzhanamirkhan-coder/SpecDecon/releases) репозитория; она открыта для всех. Берите самую новую версию (раздел **Assets** под её названием).

| Ваш компьютер | Какой файл нужен |
|---|---|
| Windows 10 (версия 1809 или новее) или Windows 11, 64-разрядная | `SpecDecon-…-windows.exe` |
| Mac с процессором Apple (M1 и новее), macOS 14.4 или новее | `SpecDecon-…-macos-apple-silicon.zip` |

На Mac с процессором Intel эта сборка не работает. Файлы «Source code» скачивать не нужно.

При первом запуске Windows и macOS показывают предупреждение. Так происходит потому, что у программы нет платной цифровой подписи Microsoft и Apple. Обходите предупреждение, только если сами скачали файл со страницы Releases этого репозитория (или получили его от человека, которому доверяете).

### Windows

1. Сохраните `.exe` в удобную папку, например на рабочий стол. Это и есть вся программа: распаковывать и устанавливать нечего, права администратора не нужны. Если браузер предупреждает, что файл скачивают нечасто, выберите «Сохранить».
2. Дважды щёлкните по файлу.
3. Если появилось синее окно **«Система Windows защитила ваш компьютер»**, нажмите **«Подробнее»**, затем **«Выполнить в любом случае»**.
4. Подождите: окно программы может появиться только через полминуты, потому что программа при каждом запуске сначала распаковывается (в первый раз дольше всего). Не запускайте её повторно.

Предупреждение появляется один раз для каждого скачанного файла. Если кнопки «Выполнить в любом случае» нет или антивирус удаляет файл, значит, запуск запрещён настройками компьютера: обратитесь к тому, кто его администрирует.

### macOS

1. Откройте скачанный `.zip` двойным щелчком (Safari часто распаковывает его сам). Появится **SpecDecon**.
2. Перетащите его в папку **«Программы»**.
3. Дважды щёлкните по SpecDecon. macOS сообщит, что не может проверить программу (разработчик не установлен). Нажмите **«Готово»**. Не нажимайте «Переместить в Корзину».
4. Откройте меню Apple → **«Системные настройки»** → **«Конфиденциальность и безопасность»** и прокрутите вниз до раздела **«Безопасность»**.
5. Рядом с сообщением о SpecDecon нажмите **«Все равно открыть»**. Эта кнопка видна около часа после попытки запуска. Если её нет, повторите шаг 3.
6. Подтвердите: нажмите «Все равно открыть» ещё раз и введите пароль от Mac (или используйте Touch ID).

Дальше программа открывается обычным двойным щелчком. С новой версией эти шаги нужно пройти снова. Начиная с macOS 15 прежний способ (щёлкнуть правой кнопкой и выбрать «Открыть») не помогает.

### Открытие файлов двойным щелчком

Файлы проектов (`.specdecon`) и шаблонов (`.specdecon-template`) можно открывать в SpecDecon двойным щелчком. Шаблон применяется к открытому спектру; если спектра нет, программа предложит его выбрать.

**macOS.** Настраивать ничего не нужно. Перенесите SpecDecon в «Программы» и один раз запустите его (пройдя предупреждение, как описано выше). Если macOS всё же спрашивает, чем открыть файл («Выберите программу для открытия документа»), выделите файл в Finder, выберите **Файл → Свойства**, в разделе **«Открывать в приложении»** укажите SpecDecon и нажмите **«Изменить все…»**.

**Windows.** Установщика у программы нет, поэтому это включается один раз вручную: **Справка → «Открывать файлы .specdecon в SpecDecon двойным щелчком…» → «Включить»**. Настройка действует только для вашей учётной записи, права администратора не нужны. Windows запоминает, где лежит `.exe`: если вы переместили или переименовали его или скачали новую версию, выберите этот пункт меню снова. Перед тем как удалить программу, настройку можно убрать кнопкой **«Удалить настройку»** в том же окне. Если Windows спрашивает, чем открыть файл, выберите SpecDecon. Пока что каждый двойной щелчок запускает ещё одно окно программы, даже если она уже открыта (и, как обычно, окно появляется не сразу).

Названия кнопок в разных версиях Windows и macOS могут немного отличаться.

---

## In English

You do not need to install Python or anything else.

### Where to get it

The ready-made files are on the repository's [Releases](https://github.com/aruzhanamirkhan-coder/SpecDecon/releases) page, open to everyone. Take the newest version (the **Assets** list under its name).

| Your computer | The file you need |
|---|---|
| Windows 10 (version 1809 or newer) or Windows 11, 64-bit | `SpecDecon-…-windows.exe` |
| Mac with an Apple chip (M1 or newer), macOS 14.4 or newer | `SpecDecon-…-macos-apple-silicon.zip` |

This build does not run on Macs with an Intel processor. You do not need the “Source code” files.

Windows and macOS warn you the first time, because the program does not carry a paid digital signature from Microsoft or Apple. Get past the warning only for a file you received from the author or downloaded yourself from the Releases page.

### Windows

1. Save the `.exe` somewhere handy, such as the Desktop. That file is the whole program: there is nothing to unzip or install, and no administrator rights are needed. If the browser warns that the file is not commonly downloaded, choose to keep it.
2. Double-click the file.
3. If a blue window says **“Windows protected your PC”**, click **“More info”**, then **“Run anyway”**.
4. Wait: the window can take half a minute to appear, because the program unpacks itself each time it starts (the first time takes longest). Do not start it again meanwhile.

The warning appears once for each downloaded file. If there is no “Run anyway” button, or the antivirus removes the file, the computer's settings do not allow it: ask whoever manages that computer.

### macOS

1. Double-click the downloaded `.zip` (Safari often unzips it by itself). **SpecDecon** appears.
2. Drag it into the **Applications** folder.
3. Double-click SpecDecon. macOS says it could not verify the app (or that the developer is unidentified). Click **“Done”**. Do not click “Move to Trash”.
4. Open the Apple menu → **System Settings** → **Privacy & Security**, and scroll down to **Security**.
5. Next to the message about SpecDecon, click **“Open Anyway”**. The button is there for about an hour after you tried to open the app. If it is missing, repeat step 3.
6. Confirm: click “Open Anyway” again and enter your Mac password (or use Touch ID).

From then on, a normal double-click opens it. A new version needs these steps again. Since macOS 15, the old way (right-click, then “Open”) no longer works.

### Opening files by double-click

Project (`.specdecon`) and template (`.specdecon-template`) files can be opened in SpecDecon by double-clicking them. A template is applied to the open spectrum; with none open, the program asks you to choose one.

**macOS.** There is nothing to set up. Move SpecDecon into Applications and open it once (getting past the warning as described above). If macOS still asks which program to use (“Choose an application to open the document”), select the file in Finder, choose **File → Get Info**, pick SpecDecon under **Open with**, and click **Change All…**.

**Windows.** The program has no installer, so you switch this on once yourself: **Help → “Open .specdecon files with SpecDecon by double-click…” → “Turn on”**. It applies to your account only and needs no administrator rights. Windows remembers where the `.exe` is: if you move or rename it, or download a new version, choose the menu item again. Before you delete the program, you can take the setting away with **“Remove”** in the same dialog. If Windows asks what to open a file with, choose SpecDecon. For now, each double-click starts another SpecDecon window, even if one is already open (and, as usual, it takes a moment to appear).

Button names can differ slightly between versions of Windows and macOS.

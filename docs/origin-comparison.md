# Сравнение с Origin, пошагово

Как разложить тот же спектр в OriginPro (Peak Analyzer) и сравнить с SpecDecon.
Названия кнопок взяты из документации OriginLab; в OriginPro 8 и в новых версиях они могут
немного отличаться. Origin работает только на Windows.

Чтобы сравнение было честным, в Origin делается **всё так же, как в SpecDecon**: те же точки
базовой линии, тот же рабочий диапазон, то же число пиков той же формы.

## Какой Origin нужен

- Для подгонки пиков нужен **OriginPro**: шаг **Fit Peaks** есть только в нём. Версию видно в
  Справке → «О программе».
- Peak Analyzer появился в версии 8, поэтому OriginPro 8 подходит. Гауссова подгонка считается
  тем же методом, что и в новых версиях.
- Если в Peak Analyzer в списке **Goal** нет **Fit Peaks (Pro)**, это обычный Origin, а не Pro.
  Тогда нужна пробная версия OriginPro (originlab.com/try).

## Подготовка: данные из SpecDecon

Не открывайте в Origin файл прибора: там десятичные запятые. Возьмите числа из SpecDecon:

1. В SpecDecon откройте спектр и выгрузите Excel (подгонка для этого не нужна).
2. В Excel на листе **Data** скопируйте два столбца: **Energy (eV)** и **Absorbance (A)**.
3. В Origin вставьте их в пустую таблицу (Book1): первый столбец — X, второй — Y.

## Часть 1. Базовая линия

4. Выделите столбец Y → меню **Analysis → Peaks and Baseline → Peak Analyzer**.
5. **Goal:** **Subtract Baseline** → **Next**.
6. **Baseline Mode:** **User Defined**.
   - Снимите галочку **Enable Auto Find**.
   - Поставьте галочку **Snap to Spectrum**.
   - Нажмите **Add** и кликните те же точки, что в SpecDecon (например 1.6, 1.9, 2.15, 2.35 эВ).
   - **Next**.
7. **Create Baseline:** Connect by → **Interpolation**, тип **Spline** → **Next**.
8. **Subtract** (или **Finish**). В таблице появится столбец «спектр минус базовая линия».

## Часть 2. Подгонка пиков

9. Выделите в новом столбце **только строки рабочего диапазона** (например 2.3–5.4 эВ).
10. Снова откройте **Peak Analyzer**. **Goal:** **Fit Peaks (Pro)** → **Next**.
11. **Baseline Mode:** линия уже вычтена, поэтому **None** (или **Constant** со значением 0) →
    **Next** до страницы **Find Peaks**.
12. **Find Peaks:** снимите автопоиск, нажмите **Add** и кликните на вершины тех же пиков, что в
    SpecDecon → **Next**.
13. **Fit Peaks:**
    - **Fit Control**: у всех пиков тип **Gaussian** (или та же форма, что в SpecDecon).
    - Параметр **y0** (сдвиг): значение **0** и галочка **Fixed**.
    - **Fit Until Converge** → **OK**.
14. **Finish**. Origin создаст лист с отчётом.

## Что с чем сравнивать

| Отчёт Origin | SpecDecon («Результаты») |
|---|---|
| Center | Center (eV) |
| FWHM | FWHM (eV) |
| Area Fit | Area |
| Area FitTP (процент) | Area (%) |
| Adj. R-Square | Скорректированный R² |

- В формуле Гаусса у Origin есть параметр **w**, и это **не** FWHM (FWHM = w·√(ln 4)).
  Сравнивайте столбец **FWHM** отчёта.
- Площадь в SpecDecon — интеграл пика по всей оси (от −∞ до +∞). Если пик сильно обрезан краем
  диапазона, площадь в Origin может посчитаться только внутри диапазона и отличаться.
- Эта инструкция не охватывает краевые полосы и подогнанный фон SpecDecon. Для сравнения берите
  подгонку без них.
- Различия в 3-м–4-м знаке нормальны. Большая разница обычно значит, что базовая линия, диапазон
  или начальные пики не совпадают.

## Источники

- [Create and Subtract Baseline with Peak Analyzer](https://docs.originlab.com/tutorials/create-subtract-baseline/)
- [Peak Fitting with Baseline](https://docs.originlab.com/tutorials/peakfitting-baseline/)
- [Peak Analyzer: Quick Start](https://docs.originlab.com/origin-help/peakanalyzer-qs/)
- [Fit Peaks page (Pro only)](https://docs.originlab.com/origin-help/fitpeak-pa/)
- [Is there a Mac version of Origin?](https://www.originlab.com/doc/Quick-Help/mac-origin)

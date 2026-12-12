# Сегментация исторических текстов и трассируемость

Задачи: [#4](https://github.com/Shellyspike/HeavenlyOracle/issues/4), [#5](https://github.com/Shellyspike/HeavenlyOracle/issues/5), [#16](https://github.com/Shellyspike/HeavenlyOracle/issues/16), [#17](https://github.com/Shellyspike/HeavenlyOracle/issues/17).

## Цифровая синология

- Donald Sturgeon. Chinese Text Project: A dynamic digital library of premodern Chinese. Digital Scholarship in the Humanities 36, Supplement 1 (2021), i101–i112. [DOI 10.1093/llc/fqz046](https://doi.org/10.1093/llc/fqz046). Описывает сочетание специализированного OCR, коллективной вычитки и API. [Проект](https://ctext.org/).
- Ho, Hou Ieong Brent; Hilde De Weerdt. [MARKUS: Text Analysis and Reading Platform](https://dh.chinese-empires.eu/markus/index.html), 2014–. Автоматическая и ручная разметка исторических китайских текстов. Дополнительная проверка: [Creating, Linking, and Analyzing Chinese and Korean Datasets: Digital Text Annotation in MARKUS and COMPARATIVUS](https://www.cambridge.org/core/journals/journal-of-chinese-history/article/creating-linking-and-analyzing-chinese-and-korean-datasets-digital-text-annotation-in-markus-and-comparativus/E44618E2A4A1DDC6C4594B5B957F0CF5).
- [Kanseki Repository](https://www.kanripo.org/) / [репозитории текстов](https://github.com/orgs/kanripo/repositories) — пример организации цифрового собрания классических китайских произведений.

Вывод: смешанный подход. Python извлекает однозначно структурированные части; агент анализирует неоднозначные границы и смысловые привязки; сборка воспроизводимо выполняется из исходных фрагментов и решений. Специальную платформу разметки для пяти источников не внедряем.

## Локаторы

- TEI Consortium, TEI P5 Guidelines, [Linking, Segmentation, and Alignment](https://www.tei-c.org/release/doc/tei-p5-doc/en/html/SA.html), включая Aggregation и Stand-off Markup. Сегменты и связи могут представлять нелинейную структуру текста. [Language Corpora](https://www.tei-c.org/release/doc/tei-p5-doc/en/html/CC.html) — дополнительный ориентир.
- W3C, [Web Annotation Data Model](https://www.w3.org/TR/annotation-model/), Recommendation, 2017 — структурированная привязка аннотаций к ресурсам и их фрагментам.
- IIIF, [Presentation API 3.0](https://iiif.io/api/presentation/3.0/) — идентификация цифровых страниц и структурных частей произведения.
- GitHub Docs, [Creating a permanent link to a code snippet](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/creating-a-permanent-link-to-a-code-snippet) — версия файла и диапазоны строк как воспроизводимые ссылки.

## Принятый подход

- Markdown с уникальными якорями и JSON-индекс; структурный поиск по `key` и `related_keys`, а не обязательное применение векторного поиска.
- `locator` — упорядоченный массив объектов для одного или нескольких исходных пассажей. Путь, диапазоны строк, URL версий исходных страниц, печатные страницы при наличии. Контрольные суммы исходников в `source_files`. Один чанк может объединять несмежные фрагменты.
- Символьные координаты допустимы в промежуточных реестрах для точных границ внутри строки. Итоговый локатор обеспечивает трассируемость, не обязан быть исполняемым правилом извлечения.
- Сохранять источник, редакцию, слой, авторство и связи. Не дробить один комментарий только потому, что он относится к нескольким чертам.
- Не внедряем полную модель TEI, W3C Annotation или IIIF: использованы принципы, а не заявлена совместимость со стандартами.

Детальные правила — `docs/chunking_rules.md`, схема — `knowledge/index.schema.json`.

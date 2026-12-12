# Поиск и извлечение текстов

Связанные задачи: [#16](https://github.com/Shellyspike/HeavenlyOracle/issues/16), [#11](https://github.com/Shellyspike/HeavenlyOracle/issues/11).

## Структурированный поиск

- **Christopher D. Manning, Prabhakar Raghavan, Hinrich Schütze. Introduction to Information Retrieval (2008).** [Электронное издание](https://nlp.stanford.edu/IR-book/information-retrieval-book.html). Учебник по информационному поиску; главы 1–2 рассматривают булев поиск и инвертированный индекс, глава 8 — оценку точности и полноты.
- **Canonical Text Services (CTS) Specification.** [Спецификация](https://github.com/cite-architecture/cts_spec/blob/master/md/specification.md). Каноническая адресация произведений, редакций и фрагментов текста; операции извлечения текстовых пассажей.
- **Elastic. Term-level queries.** [Документация Elasticsearch](https://www.elastic.co/docs/reference/query-languages/query-dsl/term-level-queries). Точное сопоставление значений структурированных полей, запросы term и terms.

## Контекст языковых моделей

- **Nelson F. Liu, Kevin Lin, John Hewitt, Ashwin Paranjape, Michele Bevilacqua, Fabio Petroni, Percy Liang. Lost in the Middle: How Language Models Use Long Contexts (2024).** [ACL Anthology](https://aclanthology.org/2024.tacl-1.9/). Исследование зависимости качества использования информации от её расположения в длинном контексте.
- **Chen Amiraz, Florin Cuconasu, Simone Filice, Zohar Karnin. The Distracting Effect: Understanding Irrelevant Passages in RAG (2025).** [ACL Anthology](https://aclanthology.org/2025.acl-long.892/). Исследование влияния нерелевантных пассажей на точность ответов при генерации с извлечением информации.

## Хранение и производительность

- **SQLite. Appropriate Uses For SQLite.** [Документация](https://www.sqlite.org/whentouse.html). Сценарии применения встроенной СУБД и критерии выбора способа хранения.
- **Victor Stinner и участники проекта pyperf. Python pyperf module.** [Документация](https://pyperf.readthedocs.io/en/latest/). Методика воспроизводимых замеров производительности Python, сбор сведений об окружении, анализ распределений и измерение памяти.

# Поиск и извлечение текстов

Связанные задачи: [#18](https://github.com/Shellyspike/HeavenlyOracle/issues/18), [#16](https://github.com/Shellyspike/HeavenlyOracle/issues/16), [#11](https://github.com/Shellyspike/HeavenlyOracle/issues/11).

## Структурированный поиск

- **Christopher D. Manning, Prabhakar Raghavan, Hinrich Schütze. Introduction to Information Retrieval (2008).** [Электронное издание](https://nlp.stanford.edu/IR-book/information-retrieval-book.html). Учебник по информационному поиску; главы 1–2 рассматривают булев поиск и инвертированный индекс, глава 8 — оценку точности и полноты.
- **Canonical Text Services (CTS) Specification.** [Спецификация](https://github.com/cite-architecture/cts_spec/blob/master/md/specification.md). Каноническая адресация произведений, редакций и фрагментов текста; операции извлечения текстовых пассажей.
- **Elastic. Term-level queries.** [Документация Elasticsearch](https://www.elastic.co/docs/reference/query-languages/query-dsl/term-level-queries). Точное сопоставление значений структурированных полей, запросы term и terms.

## Контекст языковых моделей

- **Nelson F. Liu, Kevin Lin, John Hewitt, Ashwin Paranjape, Michele Bevilacqua, Fabio Petroni, Percy Liang. Lost in the Middle: How Language Models Use Long Contexts (2024).** [ACL Anthology](https://aclanthology.org/2024.tacl-1.9/). Исследование зависимости качества использования информации от её расположения в длинном контексте.
- **Chen Amiraz, Florin Cuconasu, Simone Filice, Zohar Karnin. The Distracting Effect: Understanding Irrelevant Passages in RAG (2025).** [ACL Anthology](https://aclanthology.org/2025.acl-long.892/). Исследование влияния нерелевантных пассажей на точность ответов при генерации с извлечением информации.
- **OpenAI. GPT-5.6 Sol Model.** [Документация модели](https://developers.openai.com/api/docs/models/gpt-5.6-sol). Документированные размер контекстного окна и максимальный вывод upstream-модели; использовано в #18 для отделения характеристик модели от ограничений текущего клиента Codex.
- **OpenAI Codex. ModelInfo.** [Исходный код](https://github.com/openai/codex/blob/main/codex-rs/protocol/src/openai_models.rs). Реализация расчёта полезного контекстного окна и порога автоматического сжатия из локального каталога моделей.
- **OpenAI tiktoken. Model-to-encoding mapping.** [Исходный код](https://github.com/openai/tiktoken/blob/main/tiktoken/model.py). Сопоставление моделей семейства GPT-5 с кодировкой `o200k_base`, использованной для точного подсчёта токенов в #18.
- **OpenAI. Hooks.** [Документация Codex](https://learn.chatgpt.com/docs/hooks). Событие `PostToolUse`, формат `additionalContext`, порог `additionalContextLimit`, spilling больших результатов и покрытие Unified Exec; использовано в дополнительных проверках #18.
- **OpenAI. Codex configuration reference.** [Справочник](https://learn.chatgpt.com/docs/config-file/config-reference#tool_output_token_limit). Назначение `tool_output_token_limit` как бюджета отдельного результата инструмента в истории.
- **OpenAI Codex 0.162.1.** [Тег исходного кода](https://github.com/openai/codex/tree/rust-v0.162.1). Версия, на которой проверены отдельные лимиты Unified Exec и обработка `PostToolUse`.

## Агентное извлечение контекста

- **Anthropic. Effective context engineering for AI agents (2025).** [Статья](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents). Получение контекста по мере необходимости, компактные ссылки на материалы и сочетание первоначальной загрузки с агентным поиском.
- **Anthropic. Writing effective tools for agents — with agents (2025).** [Статья](https://www.anthropic.com/research/writing-tools-for-agents). Информативные метаданные, экономия токенов и экспериментальная оценка инструментов.
- **OpenAI. Building MCP servers for plugins and API integrations.** [Документация](https://developers.openai.com/api/docs/mcp). Разделение поиска с выдачей идентификаторов и получения полного текста по идентификатору; архитектурный ориентир, не требование использовать MCP.

## Хранение и производительность

- **SQLite. Appropriate Uses For SQLite.** [Документация](https://www.sqlite.org/whentouse.html). Сценарии применения встроенной СУБД и критерии выбора способа хранения.
- **Victor Stinner и участники проекта pyperf. Python pyperf module.** [Документация](https://pyperf.readthedocs.io/en/latest/). Методика воспроизводимых замеров производительности Python, сбор сведений об окружении, анализ распределений и измерение памяти.

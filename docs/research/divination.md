# Гадание и правила выбора текстов

Связанные задачи: [#6](https://github.com/Shellyspike/HeavenlyOracle/issues/6), [#7](https://github.com/Shellyspike/HeavenlyOracle/issues/7), [#8](https://github.com/Shellyspike/HeavenlyOracle/issues/8), [#13](https://github.com/Shellyspike/HeavenlyOracle/issues/13).

## Исследовательский вопрос

Разделить вычисление результата гадания и интерпретацию текста; выбрать исторически обоснованный порядок отбора изречений.

## Источники и ориентиры

- 周易 — канонические изречения, черты, особые 用九 и 用六; [китайская Wikisource](https://zh.wikisource.org/wiki/周易). Используемая редакция — в [реестре источников](../sources.md).
- 朱熹, 易學啟蒙 (1186), раздел 考變占 — систематизация выбора изречений в зависимости от изменяющихся черт. В проекте доступен трактат с комментариями Ху Фанпина: 胡方平, [易學啟蒙通釋, 卷下](https://zh.wikisource.org/wiki/易學啟蒙通釋_(四庫全書本)/卷下), редакция 四庫全書. Учитывать пояснения, в том числе различие вариантов при трёх изменениях; не подменять согласованную спецификацию упрощённой таблицей из современного пересказа.
- James Legge, The Yî King, Oxford: Clarendon Press, 1882, Sacred Books of the East XVI — перевод, введение и приложения; [электронное издание](https://theemeraldtablet.com/books/legge-i-ching-1882/).
- 繫辭上 — числовые соответствия и процедура со стеблями. Для [#13](https://github.com/Shellyspike/HeavenlyOracle/issues/13) учитывать вместе с классическими комментариями, отделяя символику от практического алгоритма.

## Принятый подход

- Первая версия: три монеты, шесть черт снизу вверх, значения 6–9, определение исходной и производной гексаграмм. Соответствие сторон монеты и конкретные правила задаются [#7](https://github.com/Shellyspike/HeavenlyOracle/issues/7).
- Выбор изречений: традиция Чжу Си, включая особые изречения; подробные правила согласуются в [#7](https://github.com/Shellyspike/HeavenlyOracle/issues/7). Не утверждать, что это единственная историческая традиция.
- Расчёт выполняется программно; Codex получает тексты по структурным ключам и интерпретирует результат. Проверить все 4^6 = 4096 наборов значений черт в [#8](https://github.com/Shellyspike/HeavenlyOracle/issues/8).
- Метод тысячелистника — отдельный этап [#13](https://github.com/Shellyspike/HeavenlyOracle/issues/13); не считать распределения вероятностей двух методов одинаковыми.

## Сравнение готовых реализаций ([#6](https://github.com/Shellyspike/HeavenlyOracle/issues/6))

В постановке исследования указаны:
- [ProfesseurHaipeng/iching-research-skill](https://github.com/ProfesseurHaipeng/iching-research-skill)
- [Ann1949/iching-kit](https://github.com/Ann1949/iching-kit)
- [Aoyi21/i-ching-three-coin-casting](https://github.com/Aoyi21/i-ching-three-coin-casting)
- [JinyangWang27/ichingpy](https://github.com/JinyangWang27/ichingpy)

Критерии: расчёт, выбор изречений, лицензии, тесты, структура текстовых данных и атрибуция. Результат должен находиться в `docs/algorithm_research.md`; файл пока не доступен в удалённой ветке. Этот список — предмет исследования, а не подтверждение качества, лицензий или пригодности каждого репозитория.

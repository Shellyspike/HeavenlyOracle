# Атрибуция и лицензирование

Материалы для [задачи № 22](https://github.com/Shellyspike/HeavenlyOracle/issues/22). Издания и редакции перечислены в [реестре](../sources.md).

- Open Source Initiative, [The MIT License](https://opensource.org/license/mit). Текст разрешения, уведомления и отказа от гарантий для кода.
- Wikimedia Foundation, [Terms of Use, § 7](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use#7._Licensing_of_Content), 2023. Атрибуция через историю страницы, маркировка изменений, условия распространения редакционного текста.
- Creative Commons, [BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), 2013. Условия распространения переработанных транскрипций.
- Wikimedia Commons, [контейнер DjVu тома XVI](https://commons.wikimedia.org/wiki/File:Sacred_Books_of_the_East_-_Volume_16.djvu), печатное издание 1882 года. Происхождение файла и отметка об общественном достоянии.
- Eric J. Witherspoon, [The Emerald Tablet, License](https://theemeraldtablet.com/license/) и [страница издания Легга](https://theemeraldtablet.com/books/legge-i-ching-1882/), 2026. Сведения об экземпляре, транскрипции, факсимиле, перерисовках и современных дополнениях.
- Aoyi21, [лицензия тестового набора](https://github.com/Aoyi21/i-ching-three-coin-casting/blob/39807fd04d7cbb109dfce67e2dfacd7f4a248226/LICENSE), 2026. Сверка уведомления MIT на указанной в проекте ревизии.

## Архивы Wikisource и сторонний код · № 22

### Первичные источники и условия распространения

- MediaWiki contributors. [Copyright](https://www.mediawiki.org/wiki/Copyright). Лицензия ядра, авторство и особые условия для заимствованных частей.
- MediaWiki contributors. [Skin:Vector](https://www.mediawiki.org/wiki/Skin:Vector). Условия GPL-2.0-or-later для оформления.
- MediaWiki contributors. [ResourceLoader](https://www.mediawiki.org/wiki/ResourceLoader). Различие между модулями, встроенными данными и загружаемым пакетом.
- MediaWiki contributors. [ResourceLoader/Architecture](https://www.mediawiki.org/wiki/ResourceLoader/Architecture). Подключение startup и разрешение зависимостей браузером.
- MediaWiki contributors. [Extension:DismissableSiteNotice](https://www.mediawiki.org/wiki/Extension:DismissableSiteNotice). Правила работы с анонимным уведомлением и лицензия расширения.
- MediaWiki contributors. [Help:TemplateStyles](https://www.mediawiki.org/wiki/Help:TemplateStyles). Стили участников, их очистка, область видимости и встраивание в страницу.
- Wikimedia Foundation. [Trademark policy](https://foundation.wikimedia.org/wiki/Trademark_policy). Указание происхождения, разделы о зеркалах и ложном впечатлении поддержки.
- Wikisource contributors. [Copyright policy](https://en.wikisource.org/wiki/Wikisource:Copyright_policy). Общие условия повторного использования вклада участников английского раздела.
- 维基文库贡献者. [版权信息](https://zh.wikisource.org/wiki/Wikisource:版权信息). Политика китайского раздела и атрибуция участников.
- Wikidata contributors. [Wikidata:Licensing](https://www.wikidata.org/wiki/Wikidata:Licensing). Границы CC0 для структурированных данных.
- Free Software Foundation. [GNU General Public License, version 2](https://opensource.org/license/gpl-2-0). 1991. Разделы 1–3 регулируют уведомления, самостоятельные компоненты и передачу исходников.
- Creative Commons. [CC BY-SA 4.0, Legal Code](https://creativecommons.org/licenses/by-sa/4.0/legalcode.en). 2013. Раздел 3 о ссылках на авторство, изменениях и лицензировании переработок.
- [GPLv2, полный текст в GCC](https://github.com/gcc-mirror/gcc/blob/master/COPYING), Free Software Foundation, 1991. Источник локального [экземпляра](../../LICENSES/GPL-2.0.txt).
- [CC BY-SA 4.0, текст SPDX](https://github.com/spdx/license-list-data/blob/main/text/CC-BY-SA-4.0.txt), Creative Commons, 2013. Источник локального [экземпляра](../../LICENSES/CC-BY-SA-4.0.txt).
- [InputBox, COPYING](https://github.com/wikimedia/mediawiki-extensions-InputBox/blob/wmf/1.48.0-wmf.8/COPYING), Erik Möller, 2005. [Уведомление MIT](../../LICENSES/InputBox-MIT.txt).

### Сверка с исходниками Wikimedia

Wikimedia, MediaWiki и расширения, редакции [1.48.0-wmf.7](https://github.com/wikimedia/mediawiki/tree/wmf/1.48.0-wmf.7) и [1.48.0-wmf.8](https://github.com/wikimedia/mediawiki/tree/wmf/1.48.0-wmf.8). Ссылки ниже ведут к деревьям второй версии. Код генераторов сверялся с разметкой и шаблонами в локальных файлах. Точный коммит каждого производственного узла по метатегу не устанавливается.

- [LinkedDataSchemaGenerator.php](https://github.com/wikimedia/mediawiki-extensions-Wikibase/blob/wmf/1.48.0-wmf.8/client/includes/Hooks/LinkedDataSchemaGenerator.php) — Wikibase Client, метаданные Article в JSON-LD.
- [CREDITS](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/CREDITS) — MediaWiki, перечень участников и сведения о GPL.
- [ClientHtml.php](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/includes/ResourceLoader/ClientHtml.php) — MediaWiki, формирование стартового кода и данных страницы.
- [clientprefs.js](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/resources/src/startup/clientprefs.js) — MediaWiki, неминифицированный скрипт клиентских настроек.
- [ResourceLoader.php](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/includes/ResourceLoader/ResourceLoader.php) — MediaWiki, очередь и упаковка модуля в JavaScript.
- [UserOptionsModule.php](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/includes/ResourceLoader/UserOptionsModule.php) — MediaWiki, анонимные заполнители токенов.
- [OutputPage.php](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/includes/Output/OutputPage.php) — MediaWiki, диагностический отчёт в конце страницы.
- [Hooks.php](https://github.com/wikimedia/mediawiki-extensions-DismissableSiteNotice/blob/wmf/1.48.0-wmf.8/includes/Hooks.php) — DismissableSiteNotice, подстановка анонимного сообщения.
- [Skin.php](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/includes/Skin/Skin.php) — MediaWiki, ссылка для печати.
- [Logo.mustache](https://github.com/wikimedia/mediawiki-skins-Vector/blob/wmf/1.48.0-wmf.8/includes/templates/Logo.mustache) — Vector, размеры подписи проекта.
- [TranslusionPagesModifier.php](https://github.com/wikimedia/mediawiki-extensions-ProofreadPage/blob/wmf/1.48.0-wmf.8/includes/Parser/TranslusionPagesModifier.php) — ProofreadPage, расчёт ширины ячеек.
- [CentralAuthHooks.php](https://github.com/wikimedia/mediawiki-extensions-CentralAuth/blob/wmf/1.48.0-wmf.8/includes/CentralAuthHooks.php) — CentralAuth, расположение картинки проверки входа.
- [InputBox.php](https://github.com/wikimedia/mediawiki-extensions-InputBox/blob/wmf/1.48.0-wmf.8/includes/InputBox.php) — InputBox, фон формы.
- [TemplateStylesContentProvider.php](https://github.com/wikimedia/mediawiki-extensions-TemplateStyles/blob/wmf/1.48.0-wmf.8/includes/TemplateStylesContentProvider.php) — TemplateStyles, номер редакции и область применения CSS.

### Данные снимков

- Участники английской и китайской Wikisource. [Пять реестров страниц](../../NOTICE.md#texts-and-data). Адреса и номера исходных редакций для проверки авторства.
- Участники Wikisource. [Указатель 26 редакций CSS](../../NOTICE.md#embedded-wikisource-styles). Ссылки на версии в английском и китайском разделах, число блоков и контрольные суммы отображённого CSS.

# HeavenlyOracle — credits and reuse

The [MIT license](LICENSE) covers the project’s own software, including the CLI, skill instructions, utilities, prototype and tests. Preserve the notices below with the corresponding materials. See the [source register](docs/sources.md) for editions, conversion notes, corrections and source links.

## Texts and data

The ancient Chinese works and James Legge’s 1882 translation are historical public-domain works. Modern transcriptions and editorial work have their own terms.

**Wikisource contributors.** The following manifests pair the archived pages with their source URLs and revision links. Follow the page history for contributor names. Retain these credits and manifests when sharing copies.

- [周易](sources/zhou-yi/pages.json), Chinese Wikisource.
- [周易 with Wang Bi, Han Kangbo and Xing Shu](sources/wang-bi-han-kangbo/pages.json), Chinese Wikisource.
- [Zhu Xi, 原本周易本義](sources/zhu-xi/pages.json), Chinese Wikisource.
- [Hu Fangping, 易學啟蒙通釋](sources/yi-xue-qi-meng/pages.json), Chinese Wikisource.
- [Han Kangbo, 周易註, juan 8](sources/zhouyi-siku-han/juan08-huan.md), Chinese Wikisource, revision 9741375.
- [James Legge, The Yî King](sources/legge-1882/pages.json), English Wikisource, partial transcription.

Wikisource contributors and HeavenlyOracle contributors license the editorial text and our adaptations of that text under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). We converted pages to Markdown, selected and split passages, aligned variants, corrected readings and added references, labels and cross-links. This applies to derived passages in [knowledge](knowledge), the reference guides, review tables and research notes, including the [facsimile comparison](docs/research/issue-19/facsimile_readings.tsv). For adaptations, credit contributors, link to the source and license, identify changes and use the same license. The [Wikimedia terms](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use#7._Licensing_of_Content) cover reuse. See the [archive notices](#archived-wikisource-html) for interface code and styles.

## Archived Wikisource HTML

HeavenlyOracle is an independent project. The 152 HTML files are unmodified archival snapshots of English and Chinese Wikisource. They are distributed as a collection of separate works. The project MIT license does not relicense these files. Keep this notice, the manifests, the corresponding sources and the applicable licenses together when redistributing the archive. The materials are provided without warranty.

### Contributors and page data

Credit the contributors to each linked Wikisource page, template and module through its revision and **View history**. The five manifests above identify the articles. [Wikimedia's reuse terms](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use#7._Licensing_of_Content) and the [CC BY-SA 4.0 legal code](LICENSES/CC-BY-SA-4.0.txt) apply to the community contributions used here unless a more specific notice applies. Preserve earlier credits and notices, identify any edits and share adaptations of those contributions under CC BY-SA 4.0. Public-domain works retain that status.

The Chinese site announcement inside the notice script is a separate contribution by [Chinese Wikisource editors](https://zh.wikisource.org/wiki/MediaWiki:Sitenotice) including the [anonymous notice](https://zh.wikisource.org/wiki/MediaWiki:Anonnotice). The surrounding loader is credited below. The JSON-LD article records are metadata emitted by the [Wikibase client](https://github.com/wikimedia/mediawiki-extensions-Wikibase/blob/wmf/1.48.0-wmf.8/client/includes/Hooks/LinkedDataSchemaGenerator.php). Preserve their authors, page URLs and publisher credits. Facts, IDs, timings and URLs are data. Wikidata structured entity data is [CC0](https://www.wikidata.org/wiki/Wikidata:Licensing). Publisher logo URLs are references.

### Software in the snapshots

Copyright © MediaWiki, Vector and extension contributors. Their respective software fragments are free software under the **GNU General Public License, version 2 or (at your option) any later version**, without any warranty, including merchantability or fitness for a particular purpose. See the [complete GPL version 2](LICENSES/GPL-2.0.txt), [MediaWiki copyright notice](https://www.mediawiki.org/wiki/Copyright) and [contributor list](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/CREDITS). This notice applies to the software portions, including generated interface markup where protected. The text, page data and independently distributed software retain their own terms.

The generator tags identify releases [1.48.0-wmf.7](https://github.com/wikimedia/mediawiki/tree/wmf/1.48.0-wmf.7) and [1.48.0-wmf.8](https://github.com/wikimedia/mediawiki/tree/wmf/1.48.0-wmf.8). Source paths below refer to the latter branch. The archive includes the [editable client preferences source](third_party/wikisource/clientprefs.js) and [editable inline templates](third_party/wikisource/inline.js.in), both GPL-2.0-or-later. The templates separate the rendered JavaScript from page data and restore readable spacing. The date and changes are recorded in the template. The HTML has not been edited.

| Component in the HTML | Source and attribution |
| --- | --- |
| Client classes, preference cookie, RLCONF, RLSTATE, RLPAGEMODULES | MediaWiki contributors, [ClientHtml](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/includes/ResourceLoader/ClientHtml.php) and [clientprefs.js](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/resources/src/startup/clientprefs.js). |
| RLQ, the inline user.options module and token placeholders | Roan Kattouw, Trevor Parscal and MediaWiki contributors, [ResourceLoader](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/includes/ResourceLoader/ResourceLoader.php) and [UserOptionsModule](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/includes/ResourceLoader/UserOptionsModule.php). The jQuery parameter is a name in a function signature. |
| RLQ and mw.config.set | MediaWiki contributors, [OutputPage](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/includes/Output/OutputPage.php) and ResourceLoader. The page report is JSON. |
| Anonymous site notice wrapper | Brooke Vibber, Kevin Israel, Dror S. and contributors to [DismissableSiteNotice](https://github.com/wikimedia/mediawiki-extensions-DismissableSiteNotice/blob/wmf/1.48.0-wmf.8/includes/Hooks.php). |
| Print link, interface and wordmark dimensions | [Skin](https://github.com/wikimedia/mediawiki/blob/wmf/1.48.0-wmf.8/includes/Skin/Skin.php) and [Vector 2022](https://github.com/wikimedia/mediawiki-skins-Vector/blob/wmf/1.48.0-wmf.8/includes/templates/Logo.mustache) contributors. The link calls the browser’s built-in print function. |
| Quality-cell widths and sign-in image positioning | [ProofreadPage](https://github.com/wikimedia/mediawiki-extensions-ProofreadPage/blob/wmf/1.48.0-wmf.8/includes/Parser/TranslusionPagesModifier.php) and [CentralAuth](https://github.com/wikimedia/mediawiki-extensions-CentralAuth/blob/wmf/1.48.0-wmf.8/includes/CentralAuthHooks.php) contributors. |
| Empty background attribute on three search boxes | [InputBox](https://github.com/wikimedia/mediawiki-extensions-InputBox/blob/wmf/1.48.0-wmf.8/includes/InputBox.php), copyright © 2005 Erik Möller. [MIT notice](LICENSES/InputBox-MIT.txt). |

The [offline checker](scripts/audit_wikisource.py) reads the template slots in order. It uses the literal JSON values already present in each page for the class list, configuration, state, modules, anonymous tokens, notice HTML and report. It checks every executable character against the compacted source without running the code. Keep the editable sources and checker with the HTML even when distributing a subset. Changed versions of the GPL code must carry change notices and dates and remain available under the GPL with corresponding source.

### Embedded Wikisource styles

English and Chinese Wikisource contributors provided the in-article style attributes and stylesheets under the page terms above. TemplateStyles filtered, scoped and compacted the CSS for display. We retain the resulting selectors, declarations and revision markers. The [TemplateStyles extension](https://github.com/wikimedia/mediawiki-extensions-TemplateStyles/blob/wmf/1.48.0-wmf.8/includes/TemplateStylesContentProvider.php) generates the keys. Its PHP code is separate from the styles contributed on the wikis. The table links to the source revisions and their contributor histories. Counts omit local deduplication references. Hashes are the first 12 hexadecimal digits of SHA-256 over the rendered UTF-8 CSS with LF line endings.

| Edition and CSS revision | Blocks | SHA-256 prefix |
| --- | ---: | --- |
| [en · 11285303](https://en.wikisource.org/w/index.php?oldid=11285303) | 1 | `4be17cba08a9` |
| [en · 11839257](https://en.wikisource.org/w/index.php?oldid=11839257) | 39 | `2492b2a066db` |
| [en · 13786851](https://en.wikisource.org/w/index.php?oldid=13786851) | 11 | `59908078b5bf` |
| [en · 14506028](https://en.wikisource.org/w/index.php?oldid=14506028) | 13 | `fcc99f47f3d9` |
| [en · 14767791](https://en.wikisource.org/w/index.php?oldid=14767791) | 38 | `000a048a214d` |
| [en · 14922110](https://en.wikisource.org/w/index.php?oldid=14922110) | 4 | `03b76db96064` |
| [en · 14942274](https://en.wikisource.org/w/index.php?oldid=14942274) | 2 | `376a0bac1c28` |
| [en · 15010762](https://en.wikisource.org/w/index.php?oldid=15010762) | 1 | `f866f5c1829b` |
| [en · 15431454](https://en.wikisource.org/w/index.php?oldid=15431454) | 36 | `c9ab69bb5f9b` |
| [en · 15431460](https://en.wikisource.org/w/index.php?oldid=15431460) | 40 | `8f03113706f6` |
| [en · 15431465](https://en.wikisource.org/w/index.php?oldid=15431465) | 5 | `34c0606e67b7` |
| [en · 15431479](https://en.wikisource.org/w/index.php?oldid=15431479) | 2 | `47c4227d1768` |
| [en · 15431489](https://en.wikisource.org/w/index.php?oldid=15431489) | 9 | `3c6111b9ba6b` |
| [en · 15431515](https://en.wikisource.org/w/index.php?oldid=15431515) | 1 | `754dd6cf3d8d` |
| [en · 15431518](https://en.wikisource.org/w/index.php?oldid=15431518) | 37 | `3f9c5b517a55` |
| [en · 15431519](https://en.wikisource.org/w/index.php?oldid=15431519) | 1 | `96a72f1b1326` |
| [en · 15620827](https://en.wikisource.org/w/index.php?oldid=15620827) | 40 | `7bc6ad4fd12d` |
| [en · 15675465](https://en.wikisource.org/w/index.php?oldid=15675465) | 40 | `a61a98b3bd54` |
| [en · 15690401](https://en.wikisource.org/w/index.php?oldid=15690401) | 35 | `eb7a1596ae5d` |
| [zh · 13188788](https://zh.wikisource.org/w/index.php?oldid=13188788) | 23 | `bacf95eb549e` |
| [zh · 2372785](https://zh.wikisource.org/w/index.php?oldid=2372785) | 64 | `236a33793eb3` |
| [zh · 2531726](https://zh.wikisource.org/w/index.php?oldid=2531726) | 29 | `e85360a77fb0` |
| [zh · 2552987](https://zh.wikisource.org/w/index.php?oldid=2552987) | 18 | `d89cc05f8d96` |
| [zh · 4375040](https://zh.wikisource.org/w/index.php?oldid=4375040) | 27 | `e41395c04bb8` |
| [zh · 5438529](https://zh.wikisource.org/w/index.php?oldid=5438529) | 32 | `ad3318c5a83f` |
| [zh · 9709309](https://zh.wikisource.org/w/index.php?oldid=9709309) | 23 | `57f6c414c20a` |

### References and marks

The startup and stylesheet URLs under `/w/load.php`, module names, image URLs, thumbnails, icons, source sets, font names and navigation targets are references. No ResourceLoader response bodies, font files or image bytes are included through these references. Opening the HTML in a browser may contact third-party servers. The [separate Legge illustrations](sources/legge-1882/proofread-images) have the provenance described below.

Wikisource, Wikimedia and related marks belong to their respective owners. They identify the original sites. HeavenlyOracle is independent of the Wikimedia Foundation and is neither sponsored nor endorsed by it. The [Wikimedia trademark policy](https://foundation.wikimedia.org/wiki/Trademark_policy) applies separately. This archive grants no trademark license.

## Legge’s edition and illustrations

James Legge, *The Yî King*, edited by F. Max Müller, *Sacred Books of the East* XVI, Oxford, Clarendon Press, 1882.

- [Michigan copy](https://archive.org/details/1922707.0016.002.umich.edu) and [Commons file record](https://commons.wikimedia.org/wiki/File:Sacred_Books_of_the_East_-_Volume_16.djvu). The DjVu scan, raw OCR and OCR-derived passages in [legge-1882](sources/legge-1882) reproduce the historical edition. The scan is marked public domain. The OCR includes recognition errors.
- [Princeton Theological Seminary Library copy](https://archive.org/details/sacredbooksofchi16conf), proofread transcription by [The Emerald Tablet](https://theemeraldtablet.com/books/legge-i-ching-1882/), Eric J. Witherspoon. HeavenlyOracle converted the EPUB to [Markdown](sources/legge-1882/proofread-1882.md), adjusted page breaks and note identifiers, and retained [eleven illustrations](sources/legge-1882/proofread-images) including plates, diagrams and transliteration tables. The [publisher’s terms](https://theemeraldtablet.com/license/) identify the historical texts and facsimiles as public domain and waive any rights in faithful redrawings under [CC0](https://creativecommons.org/publicdomain/zero/1.0/). The publisher reserves its original additions under CC BY-NC-SA 4.0. The collection uses the historical book and figures.

## Divination window

- The [application icon](assets/gui/heavenly-oracle.ico), [Double Rim, variant 02](https://www.figma.com/design/SVmgTrRTHnkRuLy6LAHgem/HeavenlyOracle?node-id=103-2845), was adapted for HeavenlyOracle from the project's original Wu Zhu coin artwork described below. The ICO contains four individually drawn sizes exported from Figma (16, 24, 32 and 48 px). The project distributes this adaptation under the [MIT license](LICENSE) to the extent of its applicable rights.

- The [Mandarin ducks](assets/gui/ducks.png) were created with ChatGPT specifically for HeavenlyOracle and exported from the [approved artwork](https://github.com/Shellyspike/HeavenlyOracle/issues/26#issuecomment-8096737802). The [inscribed](assets/gui/heads.svg) and [reverse](assets/gui/tails.svg) coin drawings were created for HeavenlyOracle using the [Durham University Oriental Museum Wu Zhu coin](https://www.vads.ac.uk/digital/collection/ARTWORLD/id/3302/) as a historical reference. The artwork contains no museum photograph. The project makes these graphics available under the [MIT license](LICENSE) to the extent of its applicable rights.
- [Inter](assets/gui/Inter.ttf), Copyright 2020 The Inter Project Authors. [SIL Open Font License 1.1 and copyright notice](assets/gui/Inter-OFL.txt).
- [Noto Sans SC](assets/gui/NotoSansSC.ttf), Copyright 2014–2021 Adobe, with Reserved Font Name “Source”. [SIL Open Font License 1.1 and copyright notice](assets/gui/NotoSansSC-OFL.txt).
- [Coin landings](assets/gui/coin-drop.wav) use [Coin Drop 1.wav](https://freesound.org/people/Lynx_5969/sounds/422671/) and [Coin Drop 2.wav](https://freesound.org/people/Lynx_5969/sounds/422670/) by Lynx_5969 on Freesound. Both recordings are dedicated to the public domain under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). This version uses Freesound's high-quality MP3 previews decoded to PCM, not the original WAV downloads. The project trimmed the attacks, adjusted speed and level, faded the tails and mixed contacts from takes 1, 2 and 1 at 0, 40 and 80 ms into one 48 kHz mono 16-bit PCM WAV. The links identify the source recordings.
- [PySide6 Community Edition](requirements-gui.txt) and Qt are installed separately via pip. The window uses Qt Core, Gui, Widgets, SVG and Multimedia. GUI tests also use Qt Test. These modules are available under the [GNU LGPL v3](https://www.gnu.org/licenses/lgpl-3.0.html). See [Qt licensing](https://doc.qt.io/qt-6/licensing.html) and the notices in the installed packages.

## Software and test fixtures

- [King Wen test patterns](tests/data/king_wen_aoyi.txt) transcribed from [Aoyi21’s test](https://github.com/Aoyi21/i-ching-three-coin-casting/blob/39807fd04d7cbb109dfce67e2dfacd7f4a248226/test/three-coin.test.js). Copyright © 2026 Aoyi21. The complete MIT notice is retained in the fixture.
- [Python dependencies](requirements.txt) and [research tools](scripts/requirements-retrieval-research.txt) are installed separately under their respective licenses. The public chat installation uses the Python standard library.
- The [GUI probe results](prototypes/evidence) are project test outputs. The historical examples in the [skill report](docs/oracle_skill_report.md) illustrate tests and retain the terms of their quoted sources.

The private edition described in the register is excluded from distribution. The project grants no rights to that edition. See the [publication review](docs/publication.md) for outstanding checks.

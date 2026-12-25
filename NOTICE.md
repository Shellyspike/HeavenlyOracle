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

Wikisource contributors and HeavenlyOracle contributors license the editorial text and our adaptations of that text under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). We converted pages to Markdown, selected and split passages, aligned variants, corrected readings and added references, labels and cross-links. This applies to derived passages in [knowledge](knowledge), the reference guides, review tables and research notes, including the [facsimile comparison](docs/research/issue-19/facsimile_readings.tsv). For adaptations, credit contributors, link to the source and license, identify changes and use the same license. The [Wikimedia terms](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use#7._Licensing_of_Content) cover reuse. The archived HTML includes site interface elements and scripts. The text license covers editorial content only. External image references link to files with their own credits and terms.

## Legge’s edition and illustrations

James Legge, *The Yî King*, edited by F. Max Müller, *Sacred Books of the East* XVI, Oxford, Clarendon Press, 1882.

- [Michigan copy](https://archive.org/details/1922707.0016.002.umich.edu) and [Commons file record](https://commons.wikimedia.org/wiki/File:Sacred_Books_of_the_East_-_Volume_16.djvu). The DjVu scan, raw OCR and OCR-derived passages in [legge-1882](sources/legge-1882) reproduce the historical edition. The scan is marked public domain. The OCR includes recognition errors.
- [Princeton Theological Seminary Library copy](https://archive.org/details/sacredbooksofchi16conf), proofread transcription by [The Emerald Tablet](https://theemeraldtablet.com/books/legge-i-ching-1882/), Eric J. Witherspoon. HeavenlyOracle converted the EPUB to [Markdown](sources/legge-1882/proofread-1882.md), adjusted page breaks and note identifiers, and retained [eleven illustrations](sources/legge-1882/proofread-images) including plates, diagrams and transliteration tables. The [publisher’s terms](https://theemeraldtablet.com/license/) identify the historical texts and facsimiles as public domain and waive any rights in faithful redrawings under [CC0](https://creativecommons.org/publicdomain/zero/1.0/). The publisher reserves its original additions under CC BY-NC-SA 4.0. The collection uses the historical book and figures.

## Software and test fixtures

- [King Wen test patterns](tests/data/king_wen_aoyi.txt) transcribed from [Aoyi21’s test](https://github.com/Aoyi21/i-ching-three-coin-casting/blob/39807fd04d7cbb109dfce67e2dfacd7f4a248226/test/three-coin.test.js). Copyright © 2026 Aoyi21. The complete MIT notice is retained in the fixture.
- [Python dependencies](requirements.txt) and [research tools](scripts/requirements-retrieval-research.txt) are installed separately under their respective licenses. The public chat installation uses the Python standard library.
- The [GUI probe results](prototypes/evidence) are project test outputs. The historical examples in the [skill report](docs/oracle_skill_report.md) illustrate tests and retain the terms of their quoted sources.

The private edition described in the register is excluded from distribution. The project grants no rights to that edition. See the [publication review](docs/publication.md) for outstanding checks.

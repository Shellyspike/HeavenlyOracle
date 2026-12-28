# HeavenlyOracle 天機

**[Русский](README.ru.md)**

## Ask the Book of Changes

Trying to make a decision? Looking for a fresh perspective? Or just curious what the sages of ancient China might say about your situation?

For thousands of years, philosophers, emperors, officials and scholars have studied the Book of Changes. Today you can consult it by opening a chat.

**HeavenlyOracle is your personal Celestial Chancery.**

The AI turns to ancient texts, studies the commentaries and helps you see how they relate to your question.

## More than a random hexagram

HeavenlyOracle follows the divination method of the Chinese philosopher Zhu Xi (1130–1200).

- Three coins, six throws, 64 hexagrams.
- Traditional rules for choosing which passages to read.
- Original Chinese texts and historical translations.
- Commentaries by Zhu Xi, Wang Bi and Han Kangbo.
- Interpretations of symbols, images and relationships between hexagrams.
- Links to sources you can check yourself.

Python tosses the coins, calculates the hexagrams and finds the relevant passages. The AI reads them, interprets them and talks them over with you.

## What can I ask?

- What strategy should I use to look for a new job?
- What might help me settle into an unfamiliar city?
- How should I approach a difficult conversation?
- What should I pay attention to as I prepare a new project?

Ask a specific question or simply name a topic.

If an answer intrigues you, give it a little time before tossing the coins again. Ask the oracle to explain an image, explore another commentator’s reading or consider a change in your circumstances.

## Try it

Send one request to Codex:

> Install HeavenlyOracle from https://github.com/Shellyspike/HeavenlyOracle and help me consult the Book of Changes.

Codex will set up a Python 3.11 environment, check the public collection and invite you to ask a question. If you already have the project open in Codex, just ask it to install and start HeavenlyOracle.

Once setup is complete, open the project in Codex and start a new chat. Try writing:

> I’d like to consult the Book of Changes.

Or ask your question straight away:

> What will help me cope with the changes ahead?

The oracle will take it from there.

[Installation and first reading](docs/oracle_skill.en.md)

## Ancient texts, modern tools

We wanted to build an application rooted in the traditions of I Ching interpretation. We studied the sources, compared approaches to divination, compiled reference guides and tested the algorithm on all 4,096 possible combinations of line values.

Codex interprets the texts directly in the chat. You don’t need a separate OpenAI API key.

For the curious (in Russian):

- [Sources](docs/sources.md)
- [Research on interpretation](docs/iching_interpretation_research.md)
- [Rules of divination](docs/iching_business_rules.md)
- [Test results](docs/oracle_skill_report.md)

## What’s next?

By default, Codex opens the [Windows dialog](docs/oracle_skill.en.md#divination-window-on-windows) for casting. Confirm to receive your interpretation in chat. To cast directly in chat, add “without a window” to your question.

Our plans include:

- the traditional yarrow-stalk method,
- oracles with different personalities,
- an imperial council where several advisers discuss your question.

## A note

HeavenlyOracle is for exploring Chinese philosophical traditions, reflection and entertainment. It cannot guarantee predictions or replace professional advice.

[MIT license for code](LICENSE) · [Text, image and data credits and terms](NOTICE.md)

# Consult the Book of Changes in Codex

[Русский](oracle_skill.md) · [Home](../README.md)

## One request

Use Codex with local file and terminal access, Python 3.11 and access to the repository. Send the [request in the README](../README.md#try-it). Codex follows [AGENTS.md](../AGENTS.md), prepares an isolated environment and checks the public texts using six fixed lines. You can ask your question in the same chat.

If Git is unavailable, choose **Code → Download ZIP** on GitHub. Extract the archive into a new folder, open it in Codex and repeat the request.

## Manual setup

Run `git clone https://github.com/Shellyspike/HeavenlyOracle.git` and `cd HeavenlyOracle`, or open the extracted folder containing AGENTS.md. If the project already has an isolated Python 3.11 environment, skip the first command in your block.

**Windows PowerShell** (use `python` if it is Python 3.11 and you don’t have `py`)

```powershell
py -3.11 -m venv --without-pip .venv
.\.venv\Scripts\python.exe -X utf8 scripts/check_install.py
.\.venv\Scripts\python.exe -X utf8 scripts/oracle.py --help
```

**macOS and Linux**

```sh
python3.11 -m venv --without-pip .venv
.venv/bin/python -X utf8 scripts/check_install.py
.venv/bin/python -X utf8 scripts/oracle.py --help
```

Look for `HeavenlyOracle OK` and the CLI command list. Chat needs only the Python standard library and the public collection in this repository. The CLI also loads a local private index if present. See the [Windows development instructions](oracle_skill.md#ручная-установка) for optional GUI prototype and test dependencies.

## Divination window on Windows

From the project root in PowerShell, use the existing Python 3.11 environment. Skip the first command if pip is already installed.

```powershell
.\.venv\Scripts\python.exe -m ensurepip
.\.venv\Scripts\python.exe -m pip install -r requirements-gui.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -X utf8 scripts/oracle_gui.py
```

The last command checks the dialog and prints JSON in the terminal. For an interpretation, start with a question in Codex. The skill opens the dialog by default and may request permission to run it outside the sandbox. Cast six times and confirm separately to receive the interpretation in the same chat. Cancel, Esc and the window close button discard the session.

Ask to cast “in chat without a window” to skip the dialog, including after cancellation. If the dialog cannot launch, Codex offers chat mode and waits for your consent.

## Your first question

Open the folder containing AGENTS.md as a trusted Codex project. In a new chat, choose the [project skill](../.agents/skills/heavenly-oracle/SKILL.md) from the `$` menu or type:

> $heavenly-oracle How can I approach a difficult conversation?

If you already tossed the coins, supply six values from bottom to top, for example `8 6 6 9 6 8`. Ask follow-up questions in the same chat to explore the same reading. Python works with line values. Your question and the interpretation stay in the conversation. Keep session tokens private. The CLI stores temporary retrieval data in the ignored `tmp/retrieval/` directory and removes inactive transfers after a day on the next run.

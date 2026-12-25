#!/usr/bin/env python3
"""CLI HeavenlyOracle для проверяемой передачи материалов в Codex.

Python 3.11. Только стандартная библиотека.

Все команды выводят один компактный JSON в UTF-8.
Текст вопроса CLI не принимает.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import sys
import tempfile
import time

from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from heavenly_oracle.divination import calculate_three_coins, divine
from heavenly_oracle.retrieval import Corpus, RetrievalError


PUBLIC_INDEX = ROOT / "knowledge" / "index.json"
STORE = ROOT / "tmp" / "retrieval"

DEFAULT_LIMIT = 11500
MIN_LIMIT = 1024
MAX_LIMIT = 16000

TTL = 24 * 60 * 60
LOCK_TIMEOUT = 15.0

TRANSFER_RE = re.compile(r"[0-9a-f]{32}")
SESSION_RE = re.compile(r"([0-9a-f]{64})\.([6789]{6})\.([0-9a-f]{64})")
CODE_RE = re.compile(r"[0-9a-f]{32}")
FILE_RE = re.compile(r"[0-9a-f]{32}\.json")
TEMP_RE = re.compile(r"\.write-[A-Za-z0-9_-]+\.tmp")

VERSION = 1


class OracleError(Exception):
    """Ожидаемая ошибка CLI."""


def encode(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(encode(value)).hexdigest()


def emit(value: Any) -> None:
    data = encode(value) + b"\n"
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise OracleError(message)


def safe_directory() -> None:
    for directory in (STORE.parent, STORE):
        directory.mkdir(mode=0o700, exist_ok=True)

        info = directory.lstat()

        require(
            stat.S_ISDIR(info.st_mode)
            and not directory.is_symlink()
            and not (
                getattr(info, "st_file_attributes", 0)
                & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
            ),
            "Недопустимый каталог временных файлов",
        )


def regular_file(path: Path) -> bool:
    info = path.lstat()

    return (
        stat.S_ISREG(info.st_mode)
        and not path.is_symlink()
        and info.st_nlink == 1
        and not (
            getattr(info, "st_file_attributes", 0)
            & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
        )
    )


@contextmanager
def locked() -> Iterator[None]:
    """Единая межпроцессная блокировка локального хранилища.

    Файл блокировки не удаляется. При завершении процесса ОС
    освобождает блокировку.
    """

    safe_directory()

    path = STORE / ".lock"

    if path.exists() or path.is_symlink():
        require(regular_file(path), "Недопустимый файл блокировки")

    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)

    try:
        if os.name == "nt":
            import msvcrt

            def acquire() -> None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)

            def release() -> None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

        else:
            import fcntl

            def acquire() -> None:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

            def release() -> None:
                fcntl.flock(fd, fcntl.LOCK_UN)

        deadline = time.monotonic() + LOCK_TIMEOUT

        while True:
            try:
                acquire()
                break
            except OSError as exc:
                if time.monotonic() >= deadline:
                    raise OracleError(
                        "Хранилище занято. Повторите команду"
                    ) from exc
                time.sleep(0.05)

        try:
            yield
        finally:
            release()

    finally:
        os.close(fd)


def atomic_write(path: Path, data: bytes) -> None:
    """Сохранение через временный файл в том же каталоге."""

    fd, filename = tempfile.mkstemp(
        prefix=".write-",
        suffix=".tmp",
        dir=STORE,
    )

    temporary = Path(filename)

    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())

        os.replace(temporary, path)

        if os.name != "nt":
            directory_fd = os.open(STORE, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)

    finally:
        temporary.unlink(missing_ok=True)


def cleanup(now: float | None = None) -> None:
    """Вызывать исключительно под общей блокировкой."""

    current = time.time() if now is None else now

    for path in STORE.iterdir():
        if not (
            FILE_RE.fullmatch(path.name)
            or TEMP_RE.fullmatch(path.name)
        ):
            continue

        try:
            if not regular_file(path):
                continue

            if current - path.stat().st_mtime > TTL:
                path.unlink()

        except FileNotFoundError:
            continue
        except OSError:
            # Ошибка очистки одного файла не должна уничтожать
            # возможность получить остальные материалы.
            continue


def local_secret(*, create: bool = False) -> bytes:
    path = STORE / ".session-key"

    if not path.exists():
        require(
            create and not path.is_symlink(),
            "Ключ сессий отсутствует",
        )
        atomic_write(path, secrets.token_bytes(32))

    require(regular_file(path), "Недопустимый ключ сессий")

    key = path.read_bytes()
    require(len(key) == 32, "Повреждён ключ сессий")

    return key


def sign(key: bytes, value: str) -> str:
    return hmac.new(
        key,
        value.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()


def issue_session(values: list[int]) -> str:
    nonce = secrets.token_hex(32)
    digits = "".join(map(str, values))
    body = f"{nonce}.{digits}"

    return f"{body}.{sign(local_secret(create=True), body)}"


def session_values(session: str) -> list[int]:
    match = SESSION_RE.fullmatch(session)

    require(match is not None, "Некорректный токен сессии")
    assert match is not None

    nonce, digits, signature = match.groups()
    expected = sign(local_secret(), f"{nonce}.{digits}")

    require(
        hmac.compare_digest(signature, expected),
        "Неверный токен сессии",
    )

    return [int(value) for value in digits]


def owner(session: str) -> str:
    return hashlib.sha256(session.encode("ascii")).hexdigest()


def transfer_path(transfer: str) -> Path:
    require(
        TRANSFER_RE.fullmatch(transfer) is not None,
        "Некорректный идентификатор передачи",
    )

    return STORE / f"{transfer}.json"


def fresh_transfer() -> str:
    for _ in range(10):
        transfer = secrets.token_hex(16)
        path = transfer_path(transfer)

        if not path.exists() and not path.is_symlink():
            return transfer

    raise OracleError("Не удалось создать идентификатор передачи")


def validate_limit(limit: int) -> None:
    require(
        type(limit) is int and MIN_LIMIT <= limit <= MAX_LIMIT,
        f"Допустимый предел от {MIN_LIMIT} до {MAX_LIMIT} байт",
    )


def load_corpus() -> Corpus:
    private = ROOT / "knowledge_private" / "index.json"

    return Corpus.load(
        PUBLIC_INDEX,
        private if private.is_file() else None,
    )


def save_state(state: dict[str, Any]) -> None:
    path = transfer_path(state["transfer"])

    body = encode(state)
    signature = hmac.new(
        local_secret(),
        body,
        hashlib.sha256,
    ).hexdigest()

    atomic_write(path, encode({"state": state, "mac": signature}))


def load_state(
    session: str,
    transfer: str,
) -> dict[str, Any]:
    session_values(session)

    path = transfer_path(transfer)

    require(path.exists(), "Передача отсутствует или уже завершена")
    require(regular_file(path), "Недопустимый файл передачи")

    try:
        envelope = json.loads(path.read_bytes())
        state = envelope["state"]
        signature = envelope["mac"]

        expected = hmac.new(
            local_secret(),
            encode(state),
            hashlib.sha256,
        ).hexdigest()

        require(
            isinstance(signature, str)
            and hmac.compare_digest(signature, expected),
            "Нарушена целостность файла передачи",
        )

        require(
            state["version"] == VERSION
            and state["transfer"] == transfer,
            "Несогласованный файл передачи",
        )

        require(
            hmac.compare_digest(state["owner"], owner(session)),
            "Передача принадлежит другой сессии",
        )

        return state

    except (ValueError, KeyError, TypeError, UnicodeError) as exc:
        raise OracleError("Повреждён файл передачи") from exc


def initial_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Разделяет служебные сведения и записи без разрезания текстов."""

    rows = [
        {
            "type": "calculation",
            "value": payload["calculation"],
        }
    ]

    for group in payload["groups"]:
        group_info = {
            field: group[field]
            for field in ("key", "priority", "role")
        }

        for record_id in group["ids"]:
            rows.append({
                "type": "membership",
                **group_info,
                "id": record_id,
            })

    rows.extend(
        {"type": "material", "value": record}
        for record in payload["materials"]
    )

    return rows


def material_rows(
    records: list[dict[str, Any]],
    kind: str,
) -> list[dict[str, Any]]:
    return [
        {"type": kind, "value": record}
        for record in records
    ]


def packet(
    state: dict[str, Any],
    rows: list[dict[str, Any]],
    number: int,
    total: int,
    start: int,
    code: str,
) -> dict[str, Any]:
    """Поле code всегда находится последним."""

    return {
        "transfer": state["transfer"],
        "operation": state["operation"],
        "part": number,
        "parts": total,
        "offset": start,
        "count": len(rows),
        "records": state["records"],
        "sha256": digest(rows),
        "rows": rows,
        "end": {
            "part": number,
            "count": len(rows),
            "code": code,
        },
    }


def boundaries(
    state: dict[str, Any],
    rows: list[dict[str, Any]],
) -> list[list[int]]:
    """Рассчитывает границы с учётом всей JSON-оболочки и LF."""

    limit = state["limit"]
    validate_limit(limit)

    size = len(rows)
    maximum_parts = max(1, size)
    placeholder = "0" * 32

    if not rows:
        empty = packet(state, [], 1, 1, 0, placeholder)
        require(
            len(encode(empty)) + 1 <= limit,
            "Слишком малый предел передачи",
        )
        return [[0, 0]]

    result: list[list[int]] = []
    start = 0

    while start < size:
        end = start

        while end < size:
            candidate = packet(
                state,
                rows[start:end + 1],
                maximum_parts,
                maximum_parts,
                start,
                placeholder,
            )

            if len(encode(candidate)) + 1 > limit:
                break

            end += 1

        if end == start:
            single = packet(
                state,
                rows[start:start + 1],
                maximum_parts,
                maximum_parts,
                start,
                placeholder,
            )

            required = len(encode(single)) + 1

            raise OracleError(
                f"Запись {start + 1} не помещается в часть. "
                f"Требуется до {required} байт при пределе {limit}. "
                "Запись не разделена"
            )

        result.append([start, end])
        start = end

    return result


def make_state(
    session: str,
    operation: str,
    limit: int,
    *,
    ids: list[str] | None = None,
    keys: list[str] | None = None,
) -> dict[str, Any]:
    validate_limit(limit)
    session_values(session)

    require(
        operation in {"initial", "catalog", "fetch"},
        "Неизвестная операция",
    )

    return {
        "version": VERSION,
        "transfer": fresh_transfer(),
        "owner": owner(session),
        "operation": operation,
        "limit": limit,
        "ids": ids or [],
        "keys": keys or [],
        "ready": False,
        "confirmed": 0,
        "confirmed_records": 0,
        "pending": None,
        "created": time.time(),
    }


def retrieve(
    session: str,
    state: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    calculation = calculate_three_coins(session_values(session))
    corpus = load_corpus()
    operation = state["operation"]

    if operation == "initial":
        payload = corpus.initial(calculation)
        return initial_rows(payload), payload

    if operation == "catalog":
        records = corpus.catalog(calculation)
        return material_rows(records, "catalog"), None

    records = corpus.fetch(
        ids=state["ids"],
        keys=state["keys"],
    )

    return material_rows(records, "material"), {"materials": records}


def prepare(
    session: str,
    state: dict[str, Any],
) -> list[dict[str, Any]]:
    """Сохраняет материалы, но никогда не сохраняет перечень."""

    rows, payload = retrieve(session, state)

    state["records"] = len(rows)
    state["sha256"] = digest(rows)
    state["bounds"] = boundaries(state, rows)

    if payload is not None:
        state["payload"] = payload

    state["ready"] = True
    save_state(state)

    return rows


def get_rows(
    session: str,
    state: dict[str, Any],
) -> list[dict[str, Any]]:
    if not state["ready"]:
        return prepare(session, state)

    operation = state["operation"]

    if operation == "catalog":
        # Перечень существует только в памяти текущего процесса.
        rows, _ = retrieve(session, state)

    elif operation == "initial":
        rows = initial_rows(state["payload"])

    else:
        rows = material_rows(
            state["payload"]["materials"],
            "material",
        )

    require(
        len(rows) == state["records"]
        and hmac.compare_digest(digest(rows), state["sha256"]),
        "Состав материалов изменился. Откройте новую передачу "
        "в той же сессии",
    )

    return rows


def describe(state: dict[str, Any]) -> dict[str, Any]:
    result = {
        "transfer": state["transfer"],
        "operation": state["operation"],
        "ready": state["ready"],
        "limit": state["limit"],
        "confirmed": state["confirmed"],
        "confirmed_records": state["confirmed_records"],
    }

    if state["ready"]:
        total = len(state["bounds"])

        result.update({
            "parts": total,
            "records": state["records"],
            "sha256": state["sha256"],
            "next": (
                state["confirmed"] + 1
                if state["confirmed"] < total
                else None
            ),
            "complete": (
                state["confirmed"] == total
                and state["confirmed_records"] == state["records"]
            ),
        })

    return result


def new_reading(
    values: list[int] | None,
    limit: int,
) -> dict[str, Any]:
    validate_limit(limit)

    # Проверяем доступность индекса до случайных бросков.
    load_corpus()
    local_secret(create=True)

    result = divine(line_values=values)
    session = issue_session(result["line_values"])

    state = make_state(session, "initial", limit)

    # Сначала сохраняем результат. Ошибка извлечения при read
    # не должна приводить к повторному гаданию.
    state["calculation"] = result
    save_state(state)

    return {
        "session": session,
        "line_values": result["line_values"],
        **describe(state),
    }


def open_transfer(
    session: str,
    operation: str,
    limit: int,
    ids: list[str] | None = None,
    keys: list[str] | None = None,
) -> dict[str, Any]:
    values = session_values(session)
    calculate_three_coins(values)

    if operation == "fetch":
        require(bool(ids or keys), "Укажите хотя бы один ID или ключ")
    else:
        require(not ids and not keys, "Недопустимый фильтр операции")

    state = make_state(
        session,
        operation,
        limit,
        ids=ids,
        keys=keys,
    )

    save_state(state)

    return describe(state)


def read_part(
    session: str,
    transfer: str,
    number: int,
) -> dict[str, Any]:
    state = load_state(session, transfer)

    require(
        type(number) is int
        and number == state["confirmed"] + 1,
        "Нарушена последовательность частей",
    )

    rows = get_rows(session, state)
    total = len(state["bounds"])

    require(
        1 <= number <= total,
        "Все части уже подтверждены",
    )

    start, end = state["bounds"][number - 1]

    require(
        start == state["confirmed_records"],
        "Нарушена непрерывность передачи",
    )

    selected = rows[start:end]
    pending = state["pending"]

    if pending is None:
        pending = {
            "part": number,
            "offset": start,
            "count": len(selected),
            "sha256": digest(selected),
            "code": secrets.token_hex(16),
        }
        state["pending"] = pending

    require(
        pending["part"] == number
        and pending["offset"] == start
        and pending["count"] == len(selected)
        and pending["sha256"] == digest(selected),
        "Несогласованное состояние части",
    )

    result = packet(
        state,
        selected,
        number,
        total,
        start,
        pending["code"],
    )

    require(
        len(encode(result)) + 1 <= state["limit"],
        "Превышен предел размера части",
    )

    # При ошибке stdout часть можно получить повторно.
    save_state(state)

    return result


def acknowledge(
    session: str,
    transfer: str,
    number: int,
    code: str,
    count: int,
    checksum: str,
) -> dict[str, Any]:
    state = load_state(session, transfer)

    require(state["ready"], "Передача ещё не подготовлена")

    pending = state["pending"]

    require(pending is not None, "Нет выданной части для подтверждения")
    require(
        type(number) is int
        and number == state["confirmed"] + 1
        and number == pending["part"],
        "Неверный номер подтверждаемой части",
    )

    require(
        CODE_RE.fullmatch(code) is not None
        and hmac.compare_digest(code, pending["code"]),
        "Неверный код подтверждения",
    )

    require(
        type(count) is int
        and count == pending["count"],
        "Не совпадает количество записей",
    )

    require(
        re.fullmatch(r"[0-9a-f]{64}", checksum) is not None
        and hmac.compare_digest(checksum, pending["sha256"]),
        "Не совпадает контрольная сумма части",
    )

    start, end = state["bounds"][number - 1]

    require(
        start == state["confirmed_records"]
        and start == pending["offset"]
        and end - start == count,
        "Нарушены границы подтверждаемой части",
    )

    state["confirmed"] = number
    state["confirmed_records"] = end
    state["pending"] = None

    save_state(state)

    return describe(state)


def finish(
    session: str,
    transfer: str,
    parts: int,
    records: int,
    checksum: str,
) -> dict[str, Any]:
    state = load_state(session, transfer)

    require(state["ready"], "Передача ещё не подготовлена")
    require(state["pending"] is None, "Есть неподтверждённая часть")

    require(
        type(parts) is int
        and parts == len(state["bounds"])
        and parts == state["confirmed"],
        "Подтверждены не все части",
    )

    require(
        type(records) is int
        and records == state["records"]
        and records == state["confirmed_records"],
        "Подтверждены не все записи",
    )

    require(
        re.fullmatch(r"[0-9a-f]{64}", checksum) is not None
        and hmac.compare_digest(checksum, state["sha256"]),
        "Не совпадает контрольная сумма передачи",
    )

    cursor = 0

    for start, end in state["bounds"]:
        require(
            start == cursor and start <= end <= records,
            "Некорректные границы передачи",
        )
        cursor = end

    require(cursor == records, "Передача содержит пропуск")

    # Повторно проверяем снимок непосредственно перед удалением.
    get_rows(session, state)

    transfer_path(transfer).unlink()

    return {
        "transfer": transfer,
        "complete": True,
        "deleted": True,
        "parts": parts,
        "records": records,
    }


def set_limit(
    session: str,
    transfer: str,
    limit: int,
) -> dict[str, Any]:
    validate_limit(limit)

    state = load_state(session, transfer)

    require(
        state["confirmed"] == 0,
        "После подтверждения части создайте новую передачу "
        "в той же сессии",
    )

    state["limit"] = limit
    state["pending"] = None

    if state["ready"]:
        rows = get_rows(session, state)
        state["bounds"] = boundaries(state, rows)

    save_state(state)

    return describe(state)


def citations(ids: list[str]) -> dict[str, list[str]]:
    """Локаторы Q9 уже содержат путь от корня проекта."""
    links = {}
    for record in load_corpus().fetch(ids=ids):
        targets = []
        for loc in record["locator"]:
            path = (ROOT / loc["path"]).resolve()
            require(path.is_relative_to(ROOT) and path.is_file(), "Проверьте путь источника")
            for start, end in loc["ranges"]:
                targets.append(f"{path.as_posix()}#L{start}")
        links[record["id"]] = list(dict.fromkeys(targets))
    return links


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        description="Проверяемая выдача материалов HeavenlyOracle",
        allow_abbrev=False,
    )

    commands = root.add_subparsers(dest="command", required=True)

    def command(name: str) -> argparse.ArgumentParser:
        return commands.add_parser(name, allow_abbrev=False)

    def session_argument(p: argparse.ArgumentParser) -> None:
        p.add_argument("--session", required=True)

    def transfer_arguments(p: argparse.ArgumentParser) -> None:
        session_argument(p)
        p.add_argument("--transfer", required=True)

    def limit_argument(p: argparse.ArgumentParser) -> None:
        p.add_argument("--limit", type=int, default=DEFAULT_LIMIT)

    new = command("new")
    new.add_argument("--lines", type=int, nargs=6, choices=(6, 7, 8, 9))
    limit_argument(new)

    for name in ("initial", "catalog", "fetch"):
        p = command(name)
        session_argument(p)
        limit_argument(p)

        if name == "fetch":
            p.add_argument("--id", action="append", dest="ids")
            p.add_argument("--key", action="append", dest="keys")

    cite = command("cite")
    cite.add_argument("--id", action="append", dest="ids", required=True)

    status = command("status")
    transfer_arguments(status)

    read = command("read")
    transfer_arguments(read)
    read.add_argument("--part", type=int, required=True)

    ack = command("ack")
    transfer_arguments(ack)
    ack.add_argument("--part", type=int, required=True)
    ack.add_argument("--code", required=True)
    ack.add_argument("--count", type=int, required=True)
    ack.add_argument("--sha256", required=True)

    close = command("finish")
    transfer_arguments(close)
    close.add_argument("--parts", type=int, required=True)
    close.add_argument("--records", type=int, required=True)
    close.add_argument("--sha256", required=True)

    resize = command("limit")
    transfer_arguments(resize)
    resize.add_argument("--limit", type=int, required=True)

    return root


def dispatch(args: argparse.Namespace) -> dict[str, Any]:
    name = args.command

    if name == "cite":
        return citations(args.ids)

    if name == "new":
        return new_reading(args.lines, args.limit)

    if name in {"initial", "catalog", "fetch"}:
        return open_transfer(
            args.session,
            name,
            args.limit,
            getattr(args, "ids", None),
            getattr(args, "keys", None),
        )

    if name == "status":
        state = load_state(args.session, args.transfer)
        save_state(state)
        return describe(state)

    if name == "read":
        return read_part(args.session, args.transfer, args.part)

    if name == "ack":
        return acknowledge(
            args.session,
            args.transfer,
            args.part,
            args.code,
            args.count,
            args.sha256,
        )

    if name == "finish":
        return finish(
            args.session,
            args.transfer,
            args.parts,
            args.records,
            args.sha256,
        )

    if name == "limit":
        return set_limit(args.session, args.transfer, args.limit)

    raise OracleError("Неизвестная команда")


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)

    try:
        with locked():
            cleanup()
            result = dispatch(args)

        emit(result)
        return 0

    except (OracleError, RetrievalError, ValueError) as exc:
        sys.stderr.buffer.write(encode({"error": str(exc)}) + b"\n")
        return 1

    except BrokenPipeError:
        return 1

    except OSError:
        print(
            '{"error":"Ошибка файловой системы или вывода"}',
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

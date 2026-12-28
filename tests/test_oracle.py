"""Проверки протокола CLI без случайных бросков и обращения к Codex."""

from __future__ import annotations

import copy
import importlib.util
import json
import multiprocessing
import os
import sys
import time

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def import_oracle():
    spec = importlib.util.spec_from_file_location(
        "oracle_cli",
        ROOT / "scripts" / "oracle.py",
    )

    assert spec is not None
    assert spec.loader is not None

    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    return module


oracle = import_oracle()

VALUES = [7, 7, 7, 7, 7, 7]


class FakeCorpus:
    def __init__(self):
        self.catalog_calls = 0
        self.fail = False

        self.materials = [
            {
                "id": f"record-{index}",
                "key": "01:judgment",
                "source_id": "zhouyi",
                "source": "周易",
                "author": None,
                "material": "original",
                "kind": "judgment",
                "layer": "jing",
                "locator": [index + 1],
                "text": "乾坤天地" * 70,
            }
            for index in range(9)
        ]

    def initial(self, calculation):
        if self.fail:
            raise oracle.OracleError("Ошибка извлечения")

        return {
            "calculation": calculation,
            "groups": [
                {
                    "key": "01:judgment",
                    "priority": None,
                    "role": "selected",
                    "ids": [item["id"] for item in self.materials],
                }
            ],
            "materials": copy.deepcopy(self.materials),
        }

    def catalog(self, calculation):
        self.catalog_calls += 1

        return [
            {
                "id": f"catalog-only-{index}",
                "key": "01:line:1",
                "source_id": "zhouyi",
                "source": "周易",
                "author": None,
                "material": "original",
                "kind": "line",
                "layer": "jing",
            }
            for index in range(30)
        ]

    def fetch(self, *, ids=None, keys=None):
        return [
            copy.deepcopy(item)
            for item in self.materials
            if item["id"] in (ids or [])
            or item["key"] in (keys or [])
        ]


@pytest.fixture
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(oracle, "STORE", tmp_path / "retrieval")

    fake = FakeCorpus()
    monkeypatch.setattr(oracle, "load_corpus", lambda: fake)

    def no_random(*, line_values=None):
        assert line_values is not None
        return oracle.calculate_three_coins(line_values)

    monkeypatch.setattr(oracle, "divine", no_random)

    with oracle.locked():
        yield fake


def new():
    result = oracle.new_reading(VALUES, 1800)
    return result["session"], result["transfer"]


def ack(session, transfer, packet):
    return oracle.acknowledge(
        session,
        transfer,
        packet["part"],
        packet["end"]["code"],
        len(packet["rows"]),
        packet["sha256"],
    )


def complete(session, transfer):
    received = []
    number = 1

    while True:
        packet = oracle.read_part(session, transfer, number)

        assert packet["offset"] == len(received)
        assert packet["count"] == len(packet["rows"])
        assert packet["end"]["part"] == number
        assert packet["end"]["count"] == packet["count"]
        assert packet["sha256"] == oracle.digest(packet["rows"])
        assert list(packet)[-1] == "end"
        assert list(packet["end"])[-1] == "code"

        received.extend(packet["rows"])

        status = ack(session, transfer, packet)

        if status["complete"]:
            break

        number += 1

    assert status["records"] == len(received)
    assert status["sha256"] == oracle.digest(received)

    return received, status


@pytest.mark.parametrize("values", ["866968", "677766", "999999", "666666"])
def test_real_transport(tmp_path, monkeypatch, values):
    monkeypatch.setattr(oracle, "STORE", tmp_path / "retrieval")
    lines = list(map(int, values))
    with oracle.locked():
        expected = oracle.load_corpus().initial(oracle.calculate_three_coins(lines))
        created = oracle.new_reading(lines, oracle.DEFAULT_LIMIT)
        session, transfer = created["session"], created["transfer"]
        rows, status = complete(session, transfer)
        assert oracle.digest(rows) == oracle.digest(oracle.initial_rows(expected))
        assert status["complete"]
        assert sum(row["type"] == "material" for row in rows) == len(expected["materials"])
        oracle.finish(session, transfer, status["parts"], len(rows), status["sha256"])
        assert not oracle.transfer_path(transfer).exists()


def test_confirmed_dialog_to_skill(tmp_path, monkeypatch, capsys):
    """Run the actual Qt handoff and CLI parser without generating more lines."""
    pytest.importorskip("PySide6")
    from heavenly_oracle import divination
    from test_gui_handoff import run_script

    driver = ROOT / "tests" / "test_gui_handoff.py"
    result = run_script(str(driver), "completed")
    assert result.returncode == 0, result.stderr
    values = json.loads(result.stdout)["line_values"]
    monkeypatch.setattr(oracle, "STORE", tmp_path / "retrieval")

    def forbid_random():
        pytest.fail("Repeated throws after confirmation")

    monkeypatch.setattr(divination, "generate_line_values", forbid_random)
    assert oracle.main(["new", "--lines", *map(str, values)]) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["line_values"] == values
    session, transfer = created["session"], created["transfer"]
    with oracle.locked():
        rows, status = complete(session, transfer)
        calculation = rows[0]["value"]
        assert calculation == oracle.calculate_three_coins(values)
        assert calculation["primary_hexagram"]["number"] == 64
        assert calculation["relating_hexagram"]["number"] == 35
        assert calculation["changing_lines"] == [2]
        assert any(row["type"] == "material" for row in rows)
        assert any(row["type"] == "membership" for row in rows)
        closed = oracle.finish(session, transfer, status["parts"], len(rows), status["sha256"])
        assert closed["complete"] and closed["deleted"]


def test_follow_up_reuses_session_after_finish(tmp_path, monkeypatch):
    """A follow-up can reopen the same calculation after deleting the transfer."""
    monkeypatch.setattr(oracle, "STORE", tmp_path / "retrieval")
    with oracle.locked():
        reading = oracle.new_reading([8, 9, 8, 7, 8, 7], oracle.DEFAULT_LIMIT)
        session, transfer = reading["session"], reading["transfer"]
        rows, status = complete(session, transfer)
        oracle.finish(session, transfer, status["parts"], len(rows), status["sha256"])

        def forbid_new(*args, **kwargs):
            pytest.fail("A follow-up must reuse the existing session")

        monkeypatch.setattr(oracle, "new_reading", forbid_new)
        monkeypatch.setattr(oracle, "divine", forbid_new)
        args = oracle.parser().parse_args(["initial", "--session", session])
        reopened = oracle.dispatch(args)["transfer"]
        assert reopened != transfer
        repeated, status = complete(session, reopened)
        assert repeated == rows
        closed = oracle.finish(session, reopened, status["parts"], len(rows), status["sha256"])
        assert closed["complete"] and closed["deleted"]


def test_chat_without_qt(tmp_path):
    import subprocess

    script = """
import sys
from pathlib import Path
sys.path.insert(0, "scripts")
import oracle
oracle.STORE = Path(sys.argv[1]) / "retrieval"
assert oracle.main(["new"]) == 0
assert not any(name.startswith("PySide6") for name in sys.modules)
"""
    result = subprocess.run(
        [sys.executable, "-S", "-c", script, str(tmp_path)],
        cwd=ROOT, capture_output=True, timeout=30, check=True,
    )
    reading = json.loads(result.stdout)
    assert len(reading["line_values"]) == 6
    assert reading["session"] and reading["transfer"]


def test_skill_commands_follow_parser():
    skill = ROOT / ".agents" / "skills" / "heavenly-oracle" / "SKILL.md"
    commands = set()
    for line in skill.read_text(encoding="utf-8").splitlines():
        if line.startswith("python scripts/oracle.py "):
            arguments = line.split()[2:]
            arguments = ["7" if arg in {"N", "K", "P", "R", "B"} or
                         arg in {"V1", "V2", "V3", "V4", "V5", "V6"}
                         else arg for arg in arguments]
            commands.add(oracle.parser().parse_args(arguments).command)
    assert commands == {"new", "initial", "catalog", "fetch", "status", "read",
                        "ack", "finish", "limit", "cite"}


def test_source_links_from_root():
    ids = ["zhouyi:jing:01:judgment", "zhu-xi:jing:01:judgment"]
    links = oracle.citations(ids)
    assert set(links) == set(ids)
    for record in oracle.load_corpus().fetch(ids=ids):
        for loc in record["locator"]:
            path = ROOT / loc["path"]
            assert path.is_file()
            for first, last in loc["ranges"]:
                assert f"{path.as_posix()}#L{first}" in links[record["id"]]


def test_initial_complete_and_deleted(storage):
    session, transfer = new()
    path = oracle.transfer_path(transfer)

    assert path.exists()
    assert storage.catalog_calls == 0

    rows, status = complete(session, transfer)

    assert status["parts"] > 1
    assert storage.catalog_calls == 0

    materials = [
        row["value"]
        for row in rows
        if row["type"] == "material"
    ]

    assert materials == storage.materials
    assert rows[0]["type"] == "calculation"

    result = oracle.finish(
        session,
        transfer,
        status["parts"],
        status["records"],
        status["sha256"],
    )

    assert result["deleted"]
    assert not path.exists()


def test_size_includes_envelope_and_utf8(storage):
    session, transfer = new()

    number = 1

    while True:
        packet = oracle.read_part(session, transfer, number)

        assert len(oracle.encode(packet)) + 1 <= 1800

        status = ack(session, transfer, packet)

        if status["complete"]:
            break

        number += 1


def test_repeat_read_does_not_advance(storage):
    session, transfer = new()

    first = oracle.read_part(session, transfer, 1)
    repeated = oracle.read_part(session, transfer, 1)

    assert repeated == first

    state = oracle.load_state(session, transfer)
    assert state["confirmed"] == 0


def test_no_skip_or_replay(storage):
    session, transfer = new()

    with pytest.raises(oracle.OracleError):
        oracle.read_part(session, transfer, 2)

    packet = oracle.read_part(session, transfer, 1)
    ack(session, transfer, packet)

    with pytest.raises(oracle.OracleError):
        ack(session, transfer, packet)

    with pytest.raises(oracle.OracleError):
        oracle.read_part(session, transfer, 1)


@pytest.mark.parametrize("field", ["code", "count", "sha256", "part"])
def test_wrong_confirmation_preserves_file(storage, field):
    session, transfer = new()
    packet = oracle.read_part(session, transfer, 1)

    arguments = {
        "number": packet["part"],
        "code": packet["end"]["code"],
        "count": packet["count"],
        "checksum": packet["sha256"],
    }

    if field == "code":
        arguments["code"] = "invalid"
    elif field == "count":
        arguments["count"] += 1
    elif field == "sha256":
        arguments["checksum"] = "invalid"
    else:
        arguments["number"] += 1

    with pytest.raises(oracle.OracleError):
        oracle.acknowledge(session, transfer, **arguments)

    assert oracle.transfer_path(transfer).exists()
    assert oracle.read_part(session, transfer, 1) == packet


def test_finish_before_complete(storage):
    session, transfer = new()
    packet = oracle.read_part(session, transfer, 1)

    with pytest.raises(oracle.OracleError):
        oracle.finish(
            session,
            transfer,
            packet["parts"],
            packet["records"],
            packet["sha256"],
        )

    assert oracle.transfer_path(transfer).exists()


@pytest.mark.parametrize("field", ["parts", "records", "sha256"])
def test_wrong_final_totals(storage, field):
    session, transfer = new()
    _, status = complete(session, transfer)

    args = {
        "parts": status["parts"],
        "records": status["records"],
        "checksum": status["sha256"],
    }

    if field == "sha256":
        args["checksum"] = "invalid"
    else:
        args[field] += 1

    with pytest.raises(oracle.OracleError):
        oracle.finish(session, transfer, **args)

    assert oracle.transfer_path(transfer).exists()


def test_independent_sessions_with_same_values(storage):
    s1, t1 = new()
    s2, t2 = new()

    assert s1 != s2
    assert t1 != t2

    with pytest.raises(oracle.OracleError):
        oracle.read_part(s1, t2, 1)

    with pytest.raises(oracle.OracleError):
        oracle.read_part(s2, t1, 1)

    first = oracle.read_part(s1, t1, 1)
    second = oracle.read_part(s2, t2, 1)

    assert first["end"]["code"] != second["end"]["code"]

    with pytest.raises(oracle.OracleError):
        oracle.acknowledge(
            s1,
            t1,
            1,
            second["end"]["code"],
            first["count"],
            first["sha256"],
        )


def test_changed_session_values_rejected(storage):
    session, transfer = new()
    nonce, _, signature = session.split(".")

    altered = f"{nonce}.888888.{signature}"

    with pytest.raises(oracle.OracleError):
        oracle.read_part(altered, transfer, 1)


def test_catalog_is_not_saved(storage):
    session, _ = new()

    transfer = oracle.open_transfer(
        session,
        "catalog",
        1800,
    )["transfer"]

    packet = oracle.read_part(session, transfer, 1)
    path = oracle.transfer_path(transfer)
    data = path.read_text(encoding="utf-8")

    assert "catalog-only-" not in data
    assert '"payload"' not in data
    assert storage.catalog_calls == 1

    for row in packet["rows"]:
        assert row["type"] == "catalog"
        assert "text" not in row["value"]
        assert "locator" not in row["value"]

    assert oracle.read_part(session, transfer, 1) == packet
    assert storage.catalog_calls == 2


def test_catalog_change_detected(storage, monkeypatch):
    session, _ = new()

    transfer = oracle.open_transfer(
        session,
        "catalog",
        1800,
    )["transfer"]

    oracle.read_part(session, transfer, 1)

    monkeypatch.setattr(storage, "catalog", lambda calculation: [])

    with pytest.raises(oracle.OracleError, match="изменился"):
        oracle.read_part(session, transfer, 1)

    assert oracle.transfer_path(transfer).exists()


def test_fetch_after_initial_deleted(storage):
    session, transfer = new()

    _, status = complete(session, transfer)

    oracle.finish(
        session,
        transfer,
        status["parts"],
        status["records"],
        status["sha256"],
    )

    extra = oracle.open_transfer(
        session,
        "fetch",
        1800,
        ids=["record-2"],
    )

    rows, extra_status = complete(session, extra["transfer"])

    assert len(rows) == 1
    assert rows[0]["value"]["id"] == "record-2"
    assert extra_status["complete"]


def test_fetch_by_key(storage):
    session, _ = new()

    transfer = oracle.open_transfer(
        session,
        "fetch",
        1800,
        keys=["01:judgment"],
    )["transfer"]

    rows, _ = complete(session, transfer)

    assert [row["value"] for row in rows] == storage.materials


def test_empty_catalog(storage, monkeypatch):
    monkeypatch.setattr(storage, "catalog", lambda calculation: [])

    session, _ = new()
    transfer = oracle.open_transfer(
        session,
        "catalog",
        1800,
    )["transfer"]

    rows, status = complete(session, transfer)

    assert rows == []
    assert status["parts"] == 1
    assert status["records"] == 0
    assert status["complete"]


def test_oversized_record_is_not_split(storage):
    storage.materials[0]["text"] = "乾" * 10000

    session, transfer = new()

    with pytest.raises(oracle.OracleError, match="не помещается"):
        oracle.read_part(session, transfer, 1)

    state = oracle.load_state(session, transfer)

    assert not state["ready"]
    assert state["confirmed"] == 0
    assert oracle.transfer_path(transfer).exists()


def test_resize_before_confirmation(storage):
    session, transfer = new()
    packet = oracle.read_part(session, transfer, 1)

    oracle.set_limit(session, transfer, 3000)

    replacement = oracle.read_part(session, transfer, 1)

    assert replacement["end"]["code"] != packet["end"]["code"]

    with pytest.raises(oracle.OracleError):
        ack(session, transfer, packet)

    ack(session, transfer, replacement)

    with pytest.raises(oracle.OracleError):
        oracle.set_limit(session, transfer, 4000)


def test_retry_after_retrieval_error(storage):
    session, transfer = new()
    storage.fail = True

    with pytest.raises(oracle.OracleError):
        oracle.read_part(session, transfer, 1)

    assert oracle.transfer_path(transfer).exists()

    storage.fail = False

    packet = oracle.read_part(session, transfer, 1)

    assert packet["rows"][0]["value"]["line_values"] == VALUES


def test_corrupt_file_preserved(storage):
    session, transfer = new()
    path = oracle.transfer_path(transfer)

    data = json.loads(path.read_bytes())
    data["state"]["confirmed"] = 100

    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(oracle.OracleError, match="целостность"):
        oracle.read_part(session, transfer, 1)

    assert path.exists()


def test_failed_atomic_write_preserves_previous_state(storage, monkeypatch):
    session, transfer = new()
    path = oracle.transfer_path(transfer)
    previous = path.read_bytes()

    def fail(*args):
        raise OSError("Имитированная ошибка записи")

    monkeypatch.setattr(oracle.os, "replace", fail)

    with pytest.raises(OSError):
        oracle.read_part(session, transfer, 1)

    assert path.read_bytes() == previous
    assert not list(oracle.STORE.glob(".write-*.tmp"))


def test_cleanup_only_expired_managed_files(storage):
    _, old_transfer = new()
    _, current_transfer = new()

    old = oracle.transfer_path(old_transfer)
    current = oracle.transfer_path(current_transfer)
    unknown = oracle.STORE / "unrelated.json"

    unknown.write_text("{}", encoding="utf-8")

    now = time.time()
    expired = now - oracle.TTL - 10

    os.utime(old, (expired, expired))
    os.utime(unknown, (expired, expired))

    oracle.cleanup(now)

    assert not old.exists()
    assert current.exists()
    assert unknown.exists()
    assert (oracle.STORE / ".session-key").exists()


@pytest.mark.parametrize("invalid", [
    "../file",
    "a" * 31,
    "a" * 33,
    "/tmp/file.json",
    r"C:\tmp\file",
    "A" * 32,
])
def test_invalid_transfer_id(invalid):
    with pytest.raises(oracle.OracleError):
        oracle.transfer_path(invalid)


def lock_worker(directory, ready, release):
    module = import_oracle()
    module.STORE = Path(directory)

    with module.locked():
        ready.set()
        release.wait(15)


def test_interprocess_lock(tmp_path, monkeypatch):
    directory = tmp_path / "retrieval"

    monkeypatch.setattr(oracle, "STORE", directory)
    monkeypatch.setattr(oracle, "LOCK_TIMEOUT", 0.3)

    context = multiprocessing.get_context("spawn")
    ready = context.Event()
    release = context.Event()

    process = context.Process(
        target=lock_worker,
        args=(str(directory), ready, release),
    )

    process.start()

    try:
        assert ready.wait(15)

        with pytest.raises(oracle.OracleError, match="занято"):
            with oracle.locked():
                pytest.fail("Одновременный доступ к хранилищу")

    finally:
        release.set()
        process.join(15)

        if process.is_alive():
            process.terminate()
            process.join()

    assert process.exitcode == 0

    with oracle.locked():
        oracle.cleanup()

#!/usr/bin/env python3
"""Локальные измерения производительности retrieval.

Скрипт не выводит тексты материалов, ID, имена авторов,
локаторы или пути к файлам корпуса.

Пример запуска приведён в документации к задаче №16.
"""

from __future__ import annotations

import argparse
import gc
import importlib
import itertools
import json
import math
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from heavenly_oracle.retrieval import Corpus  # noqa: E402


def json_bytes(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def json_size(value):
    return len(json_bytes(value))


def milliseconds(start):
    return (time.perf_counter_ns() - start) / 1_000_000


def load_calculator(target):
    module_name, separator, function_name = target.partition(":")

    if not separator or not module_name or not function_name:
        raise ValueError("Ожидается module:function")

    module = importlib.import_module(module_name)

    return getattr(module, function_name)


def load_corpus(args):
    return Corpus.load(args.public, args.private)


def rss_peak_bytes():
    try:
        import resource

        value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

        if sys.platform == "darwin":
            return int(value)

        if sys.platform.startswith("linux"):
            return int(value * 1024)

        return None

    except (ImportError, AttributeError):
        return None


def summary(values):
    ordered = sorted(values)

    if not ordered:
        return None

    position = math.ceil(0.95 * len(ordered)) - 1

    return {
        "count": len(ordered),
        "min_ms": round(ordered[0], 4),
        "median_ms": round(statistics.median(ordered), 4),
        "p95_ms": round(ordered[position], 4),
        "max_ms": round(ordered[-1], 4),
    }


def corpus_sizes(args):
    index_bytes = 0
    files = set()

    for path in (args.public, args.private):
        if path is None:
            continue

        path = Path(path).resolve()
        index_bytes += path.stat().st_size

        data = json.loads(path.read_text(encoding="utf-8-sig"))

        for record in data["records"]:
            material = (path.parent / record["file"]).resolve()

            if not material.is_relative_to(path.parent):
                raise ValueError("Недопустимый путь к материалу")

            files.add(material)

    return {
        "index_bytes": index_bytes,
        "markdown_files": len(files),
        "markdown_bytes": sum(path.stat().st_size for path in files),
    }


def choose_maximum(args):
    """Ищет максимальную по JSON-размеру первоначальную выдачу."""

    corpus = load_corpus(args)
    calculate = load_calculator(args.calculator)

    metadata_sizes = {}
    material_sizes = {}

    for item in corpus.search(ids=corpus.ids):
        metadata_sizes[item["id"]] = json_size(item)

    # Накапливаются только численные размеры элементов.
    # Полные материалы освобождаются по завершении каждой партии.
    ids = corpus.ids
    batch_size = 512

    for start in range(0, len(ids), batch_size):
        batch = ids[start:start + batch_size]
        materials = corpus.extract(batch)

        for item in materials:
            material_sizes[item["id"]] = json_size(item)

        del materials

    maximum = -1
    maximum_values = None
    checked = 0

    for values in itertools.product((6, 7, 8, 9), repeat=6):
        calculation = calculate(list(values))
        plan = corpus.plan(calculation)

        base = {
            "calculation": calculation,
            "groups": [
                {
                    "key": group.key,
                    "priority": group.priority,
                    "role": group.role,
                    "ids": list(group.ids),
                }
                for group in plan.groups
            ],
            "materials": [],
            "additional": [],
        }

        size = json_size(base)

        size += sum(
            material_sizes[record_id]
            for record_id in plan.initial_ids
        )

        size += max(0, len(plan.initial_ids) - 1)

        size += sum(
            metadata_sizes[record_id]
            for record_id in plan.additional_ids
        )

        size += max(0, len(plan.additional_ids) - 1)

        if size > maximum:
            maximum = size
            maximum_values = list(values)

        checked += 1

    if maximum_values is None:
        raise RuntimeError("Максимальный запрос не найден")

    actual = json_size(corpus.initial(calculate(maximum_values)))

    if actual != maximum:
        raise RuntimeError("Ошибка расчёта объёма выдачи")

    return {
        "combinations": checked,
        "values": maximum_values,
        "json_bytes": maximum,
    }


def prepare_query(args):
    if args.scenario == "all":
        return None

    calculate = load_calculator(args.calculator)

    values = [int(value) for value in args.values.split(",")]

    if len(values) != 6 or any(v not in (6, 7, 8, 9) for v in values):
        raise ValueError("Некорректные значения черт")

    return calculate(values)


def actions(corpus, calculation, scenario):
    if scenario == "all":
        ids = corpus.ids

        def search():
            return corpus.lookup(ids=ids)

        def extract(result):
            return corpus.extract(result)

        def complete():
            return corpus.fetch(ids=ids)

    else:
        def search():
            return corpus.plan(calculation)

        def extract(result):
            return corpus.extract(result.initial_ids)

        def complete():
            return corpus.initial(calculation)

    return search, extract, complete


def output_summary(value, scenario):
    if scenario == "all":
        materials = value
        additional = []
    else:
        materials = value["materials"]
        additional = value["additional"]

    return {
        "materials": len(materials),
        "additional": len(additional),
        "text_utf8_bytes": sum(
            len(item["text"].encode("utf-8"))
            for item in materials
        ),
        "json_utf8_bytes": json_size(value),
    }


def timing_worker(args):
    calculation = prepare_query(args)

    gc.collect()

    start = time.perf_counter_ns()
    corpus = load_corpus(args)
    load_ms = milliseconds(start)

    search, extract, complete = actions(
        corpus,
        calculation,
        args.scenario,
    )

    def measure_once():
        start = time.perf_counter_ns()
        found = search()
        search_ms = milliseconds(start)

        start = time.perf_counter_ns()
        fragments = extract(found)
        extract_ms = milliseconds(start)

        return search_ms, extract_ms, len(fragments)

    cold_search, cold_extract, extracted_count = measure_once()

    start = time.perf_counter_ns()
    response = complete()
    first_complete_ms = milliseconds(start)

    output = output_summary(response, args.scenario)

    if extracted_count != output["materials"]:
        raise RuntimeError("Несовпадение числа извлечённых материалов")

    del response

    searches = []
    extractions = []
    complete_times = []

    for _ in range(args.repeat):
        search_ms, extract_ms, _ = measure_once()

        searches.append(search_ms)
        extractions.append(extract_ms)

        start = time.perf_counter_ns()
        response = complete()
        complete_times.append(milliseconds(start))

        del response

    return {
        "records": len(corpus),
        "load_ms": round(load_ms, 4),
        "cold_search_ms": round(cold_search, 4),
        "cold_extract_ms": round(cold_extract, 4),
        "first_complete_after_extract_ms": round(first_complete_ms, 4),
        "warm_search": summary(searches),
        "warm_extract": summary(extractions),
        "warm_complete": summary(complete_times),
        "output": output,
        "process_peak_rss_bytes": rss_peak_bytes(),
    }


def complete_worker(args):
    """Первое полное обращение без предыдущего чтения Markdown."""

    calculation = prepare_query(args)
    gc.collect()

    start = time.perf_counter_ns()
    corpus = load_corpus(args)
    load_ms = milliseconds(start)

    _, _, complete = actions(corpus, calculation, args.scenario)

    start = time.perf_counter_ns()
    response = complete()
    query_ms = milliseconds(start)

    return {
        "load_ms": round(load_ms, 4),
        "cold_complete_ms": round(query_ms, 4),
        "load_plus_cold_complete_ms": round(load_ms + query_ms, 4),
        "output": output_summary(response, args.scenario),
        "process_peak_rss_bytes": rss_peak_bytes(),
    }


def memory_worker(args):
    """Замер памяти отдельно от временных измерений."""

    calculation = prepare_query(args)
    gc.collect()

    tracemalloc.start()

    corpus = load_corpus(args)

    current_load, peak_load = tracemalloc.get_traced_memory()

    search, extract, complete = actions(
        corpus,
        calculation,
        args.scenario,
    )

    tracemalloc.reset_peak()
    before_search = tracemalloc.get_traced_memory()[0]
    found = search()
    _, peak_search = tracemalloc.get_traced_memory()

    tracemalloc.reset_peak()
    before_extract = tracemalloc.get_traced_memory()[0]
    materials = extract(found)
    _, peak_extract = tracemalloc.get_traced_memory()

    del materials
    del found
    gc.collect()

    tracemalloc.reset_peak()
    before_complete = tracemalloc.get_traced_memory()[0]
    response = complete()
    current_complete, peak_complete = tracemalloc.get_traced_memory()

    tracemalloc.reset_peak()
    encoded = json_bytes(response)
    _, peak_serialize = tracemalloc.get_traced_memory()

    output_bytes = len(encoded)

    del encoded
    del response

    tracemalloc.stop()

    return {
        "python_after_load_bytes": current_load,
        "python_load_peak_bytes": peak_load,
        "python_search_peak_bytes": peak_search,
        "python_search_increment_bytes": max(
            0, peak_search - before_search
        ),
        "python_extract_peak_bytes": peak_extract,
        "python_extract_increment_bytes": max(
            0, peak_extract - before_extract
        ),
        "python_after_complete_bytes": current_complete,
        "python_complete_peak_bytes": peak_complete,
        "python_complete_increment_bytes": max(
            0, peak_complete - before_complete
        ),
        "python_serialization_peak_bytes": peak_serialize,
        "json_utf8_bytes": output_bytes,
        "instrumented_process_peak_rss_bytes": rss_peak_bytes(),
    }


def run_child(args, worker, scenario, values):
    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--public",
        str(Path(args.public).resolve()),
        "--calculator",
        args.calculator,
        "--repeat",
        str(args.repeat),
        "--worker",
        worker,
        "--scenario",
        scenario,
        "--values",
        ",".join(str(value) for value in values),
    ]

    if args.private:
        command.extend([
            "--private",
            str(Path(args.private).resolve()),
        ])

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode:
        raise RuntimeError(
            f"Ошибка локального измерения: {worker}, {scenario}. "
            "Проверьте схему индекса, пути и интерфейс алгоритма."
        )

    return json.loads(result.stdout)


def main_report(args):
    typical = [int(value) for value in args.values.split(",")]

    if len(typical) != 6 or any(v not in (6, 7, 8, 9) for v in typical):
        raise ValueError("Типовой запрос должен содержать шесть значений")

    maximum = run_child(args, "maximum", "max", typical)

    scenarios = {
        "typical": typical,
        "max": maximum["values"],
        "all": typical,
    }

    report = {
        "python": platform.python_version(),
        "platform": platform.system(),
        "architecture": platform.machine(),
        "mode": "combined" if args.private else "public",
        "repeat": args.repeat,
        "cold_runs": args.cold_runs,
        "corpus": corpus_sizes(args),
        "maximum_initial": maximum,
        "scenarios": {},
    }

    for scenario, values in scenarios.items():
        timings = [
            run_child(args, "timing", scenario, values)
            for _ in range(args.cold_runs)
        ]

        complete = [
            run_child(args, "complete", scenario, values)
            for _ in range(args.cold_runs)
        ]

        memory = run_child(args, "memory", scenario, values)

        output = timings[0]["output"]

        if any(item["output"] != output for item in timings + complete):
            raise RuntimeError("Нестабильный состав выдачи")

        if output["json_utf8_bytes"] != memory["json_utf8_bytes"]:
            raise RuntimeError("Нестабильный объём выдачи")

        if (
            scenario == "max"
            and output["json_utf8_bytes"] != maximum["json_bytes"]
        ):
            raise RuntimeError("Не подтверждён максимальный объём")

        report["scenarios"][scenario] = {
            "values": None if scenario == "all" else values,
            "records": timings[0]["records"],
            "output": output,
            "load": summary([item["load_ms"] for item in timings]),
            "cold_search": summary([
                item["cold_search_ms"] for item in timings
            ]),
            "cold_extract": summary([
                item["cold_extract_ms"] for item in timings
            ]),
            "cold_complete": summary([
                item["cold_complete_ms"] for item in complete
            ]),
            "load_plus_cold_complete": summary([
                item["load_plus_cold_complete_ms"]
                for item in complete
            ]),
            "warm_search_runs": [
                item["warm_search"] for item in timings
            ],
            "warm_extract_runs": [
                item["warm_extract"] for item in timings
            ],
            "warm_complete_runs": [
                item["warm_complete"] for item in timings
            ],
            "process_peak_rss_bytes": [
                item["process_peak_rss_bytes"]
                for item in complete
            ],
            "memory": memory,
        }

    return report


def parse_args():
    parser = argparse.ArgumentParser(
        description="Измерения производительности HeavenlyOracle"
    )

    parser.add_argument("--public", type=Path, required=True)
    parser.add_argument("--private", type=Path)
    parser.add_argument("--calculator", required=True)
    parser.add_argument("--repeat", type=int, default=20)
    parser.add_argument("--cold-runs", type=int, default=3)
    parser.add_argument("--values", default="7,8,9,7,8,7")

    parser.add_argument(
        "--worker",
        choices=("maximum", "timing", "complete", "memory"),
        help=argparse.SUPPRESS,
    )

    parser.add_argument(
        "--scenario",
        choices=("typical", "max", "all"),
        default="typical",
        help=argparse.SUPPRESS,
    )

    args = parser.parse_args()

    if args.repeat < 1 or args.cold_runs < 1:
        parser.error("Количество повторов должно быть положительным")

    return args


def main():
    args = parse_args()

    workers = {
        "maximum": choose_maximum,
        "timing": timing_worker,
        "complete": complete_worker,
        "memory": memory_worker,
    }

    if args.worker:
        result = workers[args.worker](args)
    else:
        result = main_report(args)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

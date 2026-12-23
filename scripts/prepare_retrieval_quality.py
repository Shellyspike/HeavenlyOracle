#!/usr/bin/env python3
"""Prepare private, local case inputs for issue 18 quality experiments."""

import argparse
import json
from pathlib import Path

from measure_retrieval_context_q8 import BASIC_FIELDS, ROOT, load, selections

CASES = (
    ("787887", "Стоит ли продолжать самостоятельно изучать язык по нынешнему плану?"),
    ("987878", "Стоит ли сейчас предложить коллегам небольшой совместный проект?"),
    ("787876", "Следует ли завершить затянувшуюся подготовку выставки и открыть её в текущем виде?"),
    ("768798", "Как поступить, если партнёр предлагает ускорить работу, а я опасаюсь снижения качества?"),
    ("696787", "Стоит ли брать на себя руководство новой волонтёрской группой?"),
    ("878969", "Следует ли передать руководство уже сложившейся группой другому участнику?"),
    ("679689", "Как лучше восстановить сотрудничество после разногласий о распределении обязанностей?"),
    ("969769", "Стоит ли сохранять первоначальную концепцию проекта после существенного изменения условий?"),
    ("696969", "Следует ли отказаться от привычного формата занятий и попробовать совершенно новый?"),
    ("999999", "Как действовать руководителю, если команда уже способна работать самостоятельно?"),
    ("666666", "Какую позицию занять в коллективе, где от меня ждут поддержки чужой инициативы?"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", type=Path, help="JSON query with ids and/or keys")
    args = parser.parse_args()
    corpus, _, extracted, _ = load(ROOT / "knowledge/index.json", ROOT / "knowledge_private/index.json")
    if args.fetch:
        query = json.loads(args.fetch.read_text(encoding="utf-8"))
        items = corpus.fetch(ids=query.get("ids"), keys=query.get("keys"))
        fields = (*BASIC_FIELDS, "text")
        print(json.dumps([{key: item[key] for key in fields if key in item} for item in items],
                         ensure_ascii=False, separators=(",", ":")))
        return
    destination = ROOT / "results/issue18-quality"
    destination.mkdir(parents=True, exist_ok=True)
    fields = (*BASIC_FIELDS, "text")
    for number, (values, question) in enumerate(CASES, 1):
        calculation, scenarios = selections(corpus, tuple(map(int, values)))
        all_ids, _ = scenarios["all"]
        main_ids, additional_ids = scenarios["main_catalog"]
        case = {"case": number, "question": question, "calculation": calculation,
                "initial_ids": main_ids, "additional_ids": additional_ids,
                "materials": [{key: extracted[record_id][key] for key in fields
                               if key in extracted[record_id]} for record_id in all_ids]}
        path = destination / f"case-{number:02d}.json"
        path.write_text(json.dumps(case, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"case {number}: {len(all_ids)} records; {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()

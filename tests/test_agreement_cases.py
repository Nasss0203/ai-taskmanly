import asyncio
import json
import logging

import pytest

from scripts.check_agreement import BE_COPY, CASES_FILE, disagreements, fastapi_modify, fastapi_writing

DATA = json.loads(CASES_FILE.read_text(encoding="utf-8"))
CASES = DATA["cases"]


def fastapi_now(case: dict) -> dict:
    logging.disable(logging.CRITICAL)
    try:
        if case["kind"] == "modify":
            return asyncio.run(fastapi_modify(case, case["nestjs"]["titles"]))
        return asyncio.run(fastapi_writing(case))
    finally:
        logging.disable(logging.NOTSET)


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_fastapi_rules_give_what_both_sides_agreed_on(case: dict) -> None:
    fastapi = fastapi_now(case)
    assert fastapi == case["fastapi"]
    if not case["known"]:
        assert disagreements(case, fastapi, case["nestjs"]) == []


def test_known_disagreements_do_not_grow() -> None:
    assert sum(case["known"] for case in CASES) <= DATA["knownBaseline"]


def test_the_nestjs_copy_is_the_same_file() -> None:
    copy = CASES_FILE.parents[2] / "be-task-management" / BE_COPY
    if not copy.exists():
        pytest.skip("be-task-management is not next to ai-taskmanly")
    assert copy.read_text(encoding="utf-8") == CASES_FILE.read_text(encoding="utf-8")

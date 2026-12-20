import argparse
import asyncio
import json
import sys
from functools import cache
from pathlib import Path
from typing import Any

from app.modules.intent.schemas.intent_schema import IntentRequest
from app.modules.intent.services.intent_rules import draft_language
from app.modules.intent.services.intent_service import IntentService
from app.modules.modification_planner.schemas.modification_planner_schema import ModificationPlannerRequest
from app.modules.modification_planner.services.modification_planner_service import ModificationPlannerService
from app.modules.page_intent.schemas.page_intent_schema import PageIntentRequest
from app.modules.page_intent.services.page_intent_service import PageIntentService

ROOT = Path(__file__).resolve().parents[1]
CASES_FILE = ROOT / "evaluation" / "agreement_cases.json"
BE_COPY = Path("src/modules/ai_assistant/application/services/ai-agreement.cases.json")
PAGE_ID = "00000000-0000-4000-8000-000000000001"
SELECTED = "Cả nhóm họp xong sớm hôm nay."
MODEL = "MODEL"
WRITING_ACTIONS_DECIDED = ("IMPROVE", "SHORTEN", "EXPAND", "SUMMARIZE", "TRANSLATE", "CONTINUE")


class NoModel:
    provider_name = "none"
    model_name = "none"

    def __init__(self) -> None:
        self.called = False

    async def generate(self, *args: Any, **kwargs: Any) -> Any:
        self.called = True
        raise RuntimeError("rules only")


@cache
def contexts(source: str) -> dict[str, Any]:
    from scripts.evaluate_generation import CONTEXTS

    if source == "dev2":
        from scripts.evaluate_natural_vi import split_bank

        return split_bank("dev2")[0].get("contexts") or CONTEXTS
    return CONTEXTS


def collect_cases(be: Path) -> list[dict[str, Any]]:
    from evaluation.natural_vi_generator import generate
    from scripts.evaluate_generation import CONTEXTS
    from scripts.evaluate_natural_vi import _sample_pages, split_bank

    cases: list[dict[str, Any]] = []
    for split in ("dev", "dev2"):
        bank, seed, _ = split_bank(split)
        sets = generate(bank, seed)
        pages, open_id = _sample_pages(bank["modify"])
        known = bank.get("contexts") or CONTEXTS
        for case in sets["modify"]:
            cases.append({
                "id": f"{split}:{case['id']}", "kind": "modify", "text": case["instruction"],
                "pages": pages, "currentPageId": open_id if case.get("current") else None,
                "context": {"source": split, "key": case["page"]},
                "pageTitle": known[case["page"]]["page"]["title"],
                "refuse": bool(case["expect"].get("refuse")),
            })
        for case in sets["writing"]:
            cases.append({"id": f"{split}:{case['id']}", "kind": "writing", "text": case["instruction"],
                          "selectedText": case.get("selectedText")})

    def current(case_id: str, text: str, key: str, refuse: bool) -> dict[str, Any]:
        title = CONTEXTS[key]["page"]["title"]
        return {"id": case_id, "kind": "modify", "text": text, "pages": [{"id": PAGE_ID, "title": title}],
                "currentPageId": PAGE_ID, "context": {"source": "gen", "key": key}, "pageTitle": title,
                "refuse": refuse}

    for line in (ROOT / "evaluation" / "generation_cases.jsonl").read_text(encoding="utf-8").splitlines():
        case = json.loads(line) if line.strip() else None
        if case and case.get("capability") == "planner":
            cases.append(current(f"gen:{case['id']}", case["instruction"], case["context"],
                                 bool(case["expect"].get("refuse"))))
    admission = json.loads((be / BE_COPY.parent / "ai-modification-admission.cases.json").read_text(encoding="utf-8"))
    for name, items in admission.items():
        if isinstance(items, list):
            for item in items:
                cases.append(current(f"adm:{name}:{item['id']}", item["text"], "meeting", name.startswith("refuse")))
    for line in (ROOT / "evaluation" / "draft_cases.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            case = json.loads(line)
            cases.append({"id": f"draft:{case['id']}", "kind": "writing", "text": case["text"],
                          "selectedText": SELECTED if case.get("selection") else None})
    return cases


async def fastapi_modify(case: dict[str, Any], titles: list[str]) -> dict[str, Any]:
    current = case.get("currentPageId")
    model = NoModel()
    try:
        response = await IntentService(model).process(IntentRequest(instruction=case["text"], currentPageId=current,
                                                                    pageTitles=titles))
        intent = MODEL if model.called else response.result.intent
    except Exception:
        intent = MODEL
    model = NoModel()
    page_intent: dict[str, Any] | None
    try:
        found = await PageIntentService(model).process(PageIntentRequest(instruction=case["text"], currentPageId=current,
                                                                         pageTitles=titles))
        page_intent, source = found.result.model_dump(mode="json"), "rules"
    except Exception:
        page_intent, source = None, MODEL
    if model.called and current and not titles:
        page_intent = {"intent": "MODIFY_PAGE", "referenceType": "CURRENT_PAGE", "pageReference": None,
                       "instruction": case["text"], "needsClarification": False}
        source = "assumed"
    elif model.called:
        page_intent, source = None, MODEL
    plan = None
    if page_intent and page_intent.get("intent") == "MODIFY_PAGE" and page_intent.get("instruction"):
        model = NoModel()
        try:
            planned = await ModificationPlannerService(model).process(ModificationPlannerRequest(
                instruction=page_intent["instruction"], context=contexts(case["context"]["source"])[case["context"]["key"]]))
            if not model.called:
                plan = {"status": planned.result.status,
                        "operations": [{"type": operation.type} for operation in planned.result.operations]}
        except Exception:
            plan = None
    return {"intent": intent, "pageIntent": page_intent, "pageIntentSource": source, "plan": plan}


async def fastapi_writing(case: dict[str, Any]) -> dict[str, Any]:
    model = NoModel()
    try:
        response = await IntentService(model).process(IntentRequest(instruction=case["text"],
                                                                    selectedText=case.get("selectedText")))
    except Exception:
        return {"intent": MODEL, "result": None, "draftLanguage": draft_language(case["text"])}
    if model.called:
        return {"intent": MODEL, "result": None, "draftLanguage": draft_language(case["text"])}
    return {"intent": response.result.intent, "result": response.result.model_dump(mode="json"),
            "draftLanguage": draft_language(case["text"])}


def draft_intent(language: str | None) -> dict[str, Any]:
    return {"intent": "WRITING", "writingAction": "DRAFT", "language": language, "needsClarification": False}


def modify_items(case: dict[str, Any], fastapi: dict[str, Any]) -> dict[str, Any]:
    return {"id": case["id"], "instruction": case["text"], "pageTitle": case["pageTitle"], "pages": case["pages"],
            **({"currentPageId": case["currentPageId"]} if case.get("currentPageId") else {}),
            "pageIntent": fastapi["pageIntent"]}


def compared(case: dict[str, Any], fastapi: dict[str, Any]) -> bool:
    if case["kind"] == "writing":
        return True
    page_intent = fastapi["pageIntent"]
    return (fastapi["intent"] in ("MODIFY_PAGE", MODEL) and page_intent is not None
            and page_intent.get("intent") == "MODIFY_PAGE")


def disagreements(case: dict[str, Any], fastapi: dict[str, Any], nestjs: dict[str, Any]) -> list[str]:
    if not compared(case, fastapi):
        return []
    if case["kind"] == "writing":
        found: list[str] = []
        if fastapi["intent"] == "WRITING" and not nestjs.get("source"):
            found.append("L3")
        action = (fastapi.get("result") or {}).get("writingAction")
        decided_other = fastapi["intent"] == "WRITING" and action in WRITING_ACTIONS_DECIDED
        if not case.get("selectedText") and nestjs.get("draftSource") and action != "DRAFT" and not decided_other:
            found.append("L4")
        return found
    plan = fastapi["plan"]
    draft = plan is not None and plan["status"] == "PLAN_READY"
    if case.get("refuse"):
        return ["L5"] if draft else []
    found = []
    if draft and (nestjs.get("withPlan") or {}).get("stage") != "admitted":
        found.append("L1")
    admission = nestjs.get("admission") or {}
    if admission.get("stage") == "admitted" and admission.get("relaxedOnly") and plan is None:
        found.append("L2")
    return found


async def build(be: Path) -> list[dict[str, Any]]:
    from scripts.evaluate_end_to_end import run_probe

    cases = collect_cases(be)
    modify = [case for case in cases if case["kind"] == "modify"]
    titles = run_probe(be, [{"id": case["id"], "kind": "titles", "instruction": case["text"], "pages": case["pages"]}
                            for case in modify], quiet=True)
    rows = []
    for case in cases:
        if case["kind"] == "modify":
            found = titles[case["id"]]["titles"]
            rows.append({**case, "nestjs": {"titles": found}, "fastapi": await fastapi_modify(case, found)})
        else:
            rows.append({**case, "nestjs": {}, "fastapi": await fastapi_writing(case)})
    first = []
    for row in rows:
        if row["kind"] == "modify" and row["fastapi"]["pageIntent"] is not None:
            first.append(modify_items(row, row["fastapi"]))
        elif row["kind"] == "writing":
            if row["fastapi"]["intent"] == "WRITING":
                first.append({"id": f"{row['id']}#source", "kind": "writing", "instruction": row["text"],
                              "selectedText": row.get("selectedText"), "intent": row["fastapi"]["result"]})
            if not row.get("selectedText"):
                first.append({"id": f"{row['id']}#draft", "kind": "writing", "instruction": row["text"],
                              "selectedText": None, "intent": draft_intent(row["fastapi"]["draftLanguage"])})
    answered = run_probe(be, first, quiet=True)
    second = [{**modify_items(row, row["fastapi"]), "plan": row["fastapi"]["plan"], "planProvider": "rules"}
              for row in rows if row["kind"] == "modify" and row["fastapi"]["plan"] is not None
              and row["fastapi"]["pageIntent"] is not None]
    checked = run_probe(be, second, quiet=True) if second else {}
    for row in rows:
        if row["kind"] == "modify":
            row["nestjs"]["admission"] = answered.get(row["id"])
            row["nestjs"]["withPlan"] = checked.get(row["id"])
        else:
            source = (answered.get(f"{row['id']}#source") or {}).get("source")
            draft = (answered.get(f"{row['id']}#draft") or {}).get("source")
            row["nestjs"] = {"source": source is not None, "draftSource": draft is not None}
        row["compared"] = compared(row, row["fastapi"])
        row["disagreements"] = disagreements(row, row["fastapi"], row["nestjs"])
    return rows


def report(rows: list[dict[str, Any]]) -> dict[str, Any]:
    kinds = ("L1", "L2", "L3", "L4", "L5")
    summary: dict[str, Any] = {}
    for kind in ("modify", "writing"):
        part = [row for row in rows if row["kind"] == kind]
        summary[kind] = {"cases": len(part), "compared": sum(row["compared"] for row in part),
                         **{name: sum(name in row["disagreements"] for row in part) for name in kinds}}
    return summary


def page_set(case: dict[str, Any]) -> str:
    source = case["context"]["source"]
    return source if source != "gen" else f"gen:{case['context']['key']}"


def stored(rows: list[dict[str, Any]], known: set[str], baseline: int) -> dict[str, Any]:
    keep = ("id", "kind", "text", "selectedText", "currentPageId", "context", "pageTitle", "refuse",
            "fastapi", "nestjs", "disagreements")
    page_sets = {page_set(row): row["pages"] for row in rows if row["kind"] == "modify"}
    return {
        "_note": "A7-DT (prompt 2026-11-23/02): kết quả chỉ bằng luật của FastAPI và NestJS cho cùng câu. "
                 "Sinh bằng `python -m scripts.check_agreement --be ../be-task-management --write`; "
                 "bản chép ở be-task-management phải giống hệt. Không sửa tay.",
        "knownBaseline": baseline,
        "pageSets": page_sets,
        "cases": [{**{key: row[key] for key in keep if key in row},
                   **({"pages": page_set(row)} if row["kind"] == "modify" else {}),
                   "known": row["id"] in known} for row in rows],
    }


async def main(args: argparse.Namespace) -> int:
    rows = await build(args.be)
    summary = report(rows)
    print(json.dumps(summary, ensure_ascii=False))
    previous = json.loads(CASES_FILE.read_text(encoding="utf-8")) if CASES_FILE.exists() else None
    was_known = {case["id"] for case in previous["cases"] if case.get("known")} if previous else set()
    lagging = [row for row in rows if row["disagreements"]]
    for row in lagging:
        print(row["id"], ",".join(row["disagreements"]), row["text"])
    drafted = {case["id"] for case in previous["cases"] if case["kind"] == "modify"
               and (case["fastapi"].get("plan") or {}).get("status") == "PLAN_READY"} if previous else set()
    lost = [row for row in rows if row["id"] in drafted and not row.get("refuse")
            and (row["fastapi"]["plan"] or {}).get("status") != "PLAN_READY"]
    if lost:
        print(f"{len(lost)} câu không thuộc nhóm phải chặn bị mất nháp:", file=sys.stderr)
        for row in lost:
            print(" ", row["id"], row["text"], file=sys.stderr)
        return 1
    accepted = set(args.accept_known or [])
    new = [row for row in lagging if previous is not None and row["id"] not in was_known | accepted]
    if new:
        print(f"{len(new)} câu lệch mới, chưa có trong known:", file=sys.stderr)
        for row in new:
            print(" ", row["id"], ",".join(row["disagreements"]), row["text"], file=sys.stderr)
        return 1
    if args.write:
        known = {row["id"] for row in lagging}
        baseline = min(previous["knownBaseline"], len(known)) if previous else len(known)
        text = json.dumps(stored(rows, known, baseline), ensure_ascii=False, indent=1) + "\n"
        CASES_FILE.write_text(text, encoding="utf-8")
        (args.be / BE_COPY).write_text(text, encoding="utf-8")
        print(f"đã ghi {CASES_FILE.name}: {len(rows)} câu, known {len(known)}, mốc {baseline}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--be", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--accept-known", action="append")
    raise SystemExit(asyncio.run(main(parser.parse_args())))

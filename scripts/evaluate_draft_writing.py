import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from app.core.exceptions import WritingNotDoneError
from app.modules.intent.services.intent_rules import draft_result
from app.modules.writing.schemas import WritingAction, WritingRequest
from app.modules.writing.services import WritingService
from app.modules.writing.services.writing_check import invented_detail
from scripts.evaluate_end_to_end import build_services, close_services

DONE, AGAIN, NOT_DONE, ERROR = "dat", "sinh_lai", "chua_lam_tot", "loi"


class Recorder:
    def __init__(self, provider: Any) -> None:
        self.provider = provider
        self.provider_name = provider.provider_name
        self.model_name = provider.model_name
        self.texts: list[str] = []

    async def generate(self, *args: Any, **kwargs: Any) -> Any:
        generation = await self.provider.generate(*args, **kwargs)
        self.texts.append(generation.text)
        return generation


async def run_once(service: WritingService, recorder: Recorder, case: dict[str, Any]) -> dict[str, Any]:
    intent = draft_result(case["text"])
    language = intent.language if intent is not None else None
    recorder.texts = []
    row: dict[str, Any] = {"id": case["id"]}
    try:
        response = await service.process(WritingRequest(action=WritingAction.DRAFT, text=case["text"],
                                                        language=language))
        row["outcome"] = DONE if len(recorder.texts) == 1 else AGAIN
        row["result"] = response.result
        row["resultInvented"] = invented_detail(case["text"], response.result)
    except WritingNotDoneError as exc:
        row["outcome"], row["problem"] = NOT_DONE, str(exc)
    except Exception as exc:
        row["outcome"], row["error"] = ERROR, type(exc).__name__
    row["generations"] = [{"text": text, "invented": invented_detail(case["text"], text)} for text in recorder.texts]
    return row


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    generations = [item for row in rows for item in row["generations"]]
    counts = {name: sum(row["outcome"] == name for row in rows) for name in (DONE, AGAIN, NOT_DONE, ERROR)}
    return {
        "runs": len(rows),
        **counts,
        "notDoneRate": round(counts[NOT_DONE] / len(rows), 3) if rows else 0.0,
        "generations": len(generations),
        "generationsInvented": sum(item["invented"] for item in generations),
        "firstInvented": sum(row["generations"][0]["invented"] for row in rows if row["generations"]),
        "resultsInvented": sum(bool(row.get("resultInvented")) for row in rows),
    }


async def main(args: argparse.Namespace) -> int:
    from app.core.config import get_settings

    cases = [json.loads(line) for line in args.cases.read_text(encoding="utf-8").splitlines() if line.strip()]
    cases = [case for case in cases if case.get("action") == "DRAFT"]
    services = build_services(get_settings())
    recorder = Recorder(services.writer_provider)
    service = WritingService(llm_provider=recorder)
    rows: list[dict[str, Any]] = []
    try:
        for run in range(args.runs):
            for case in cases:
                row = await run_once(service, recorder, case)
                row["run"] = run + 1
                rows.append(row)
                print(row["id"], row["run"], row["outcome"],
                      [item["invented"] for item in row["generations"]], flush=True)
    finally:
        await close_services(services)
    summary = summarize(rows)
    by_case = {case["id"]: summarize([row for row in rows if row["id"] == case["id"]]) for case in cases}
    print(json.dumps(summary, ensure_ascii=False))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({"model": services.writer_provider.model_name, "summary": summary,
                                           "byCase": by_case, "rows": rows}, ensure_ascii=False, indent=1),
                               encoding="utf-8")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--output", type=Path)
    raise SystemExit(asyncio.run(main(parser.parse_args())))

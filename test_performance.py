"""Non-interactive performance test — runs both demo PRs through the full pipeline."""
from __future__ import annotations
import asyncio, os, time, uuid
from dotenv import load_dotenv
load_dotenv()

# patch console.input so the script never blocks
import rich.console as _rc
def _auto_input(self, prompt="", *a, **kw):
    print(f"  [AUTO] {prompt.strip()}", flush=True)
    if "approve/reject/edit" in prompt.lower():
        return "approve"
    return "This is an automated performance test answer."
_rc.Console.input = _auto_input

# patch post_review_comment to avoid actually posting
from common import github as _gh
_real_post = _gh.post_review_comment
def _dry_post(pr_url: str, body: str) -> None:
    print(f"  [DRY-RUN] Would post comment to {pr_url} ({len(body)} chars)")
_gh.post_review_comment = _dry_post

os.environ.setdefault("GITHUB_USER", "perf-test-runner")

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from exercises.exercise_4_audit import build_graph, handle_interrupt
from common.schemas import AUTO_APPROVE_THRESHOLD, ESCALATE_THRESHOLD

PR1 = "https://github.com/VinUni-AI20k/PR-Demo/pull/1"
PR2 = "https://github.com/VinUni-AI20k/PR-Demo/pull/2"


async def run_pr(pr_url: str, label: str) -> dict:
    thread_id = str(uuid.uuid4())
    t_total = time.monotonic()
    async with AsyncSqliteSaver.from_conn_string("hitl_perf_test.db") as cp:
        await cp.setup()
        app = build_graph(cp)
        cfg = {"configurable": {"thread_id": thread_id}}
        result = await app.ainvoke({"pr_url": pr_url, "thread_id": thread_id}, cfg)
        interrupt_count = 0
        while "__interrupt__" in result:
            interrupt_count += 1
            payload = result["__interrupt__"][0].value
            result = await app.ainvoke(Command(resume=handle_interrupt(payload)), cfg)

    elapsed_ms = int((time.monotonic() - t_total) * 1000)
    analysis = result.get("analysis")
    return {
        "pr": label, "pr_url": pr_url, "thread_id": thread_id,
        "confidence": analysis.confidence if analysis else None,
        "route": result.get("decision"),
        "final_action": result.get("final_action"),
        "interrupts": interrupt_count,
        "total_ms": elapsed_ms,
        "comments": len(analysis.comments) if analysis else 0,
        "risk_factors": analysis.risk_factors if analysis else [],
        "escalation_questions": analysis.escalation_questions if analysis else [],
        "summary": analysis.summary[:150] if analysis else "",
        "confidence_reasoning": (analysis.confidence_reasoning[:120] if analysis else ""),
    }


async def main():
    print("\n" + "="*65)
    print("  HITL PR Review Agent — Performance Test")
    print(f"  Model    : {os.environ.get('LLM_MODEL', 'gpt-4o-mini (default)')}")
    print(f"  Thresholds: auto >= {AUTO_APPROVE_THRESHOLD:.0%}  |  escalate < {ESCALATE_THRESHOLD:.0%}")
    print("="*65)

    results = []
    for pr_url, label in [(PR1, "PR#1 — priority field"), (PR2, "PR#2 — login+sync")]:
        print(f"\n{'─'*55}")
        print(f"  Testing: {label}")
        print(f"{'─'*55}")
        r = await run_pr(pr_url, label)
        results.append(r)
        conf_str = f"{r['confidence']:.0%}" if r['confidence'] is not None else "N/A"
        print(f"\n  confidence         : {conf_str}")
        print(f"  confidence_reason  : {r['confidence_reasoning']}")
        print(f"  route              : {r['route']}")
        print(f"  final_action       : {r['final_action']}")
        print(f"  interrupts         : {r['interrupts']}")
        print(f"  total_time         : {r['total_ms']} ms")
        print(f"  llm_comments       : {r['comments']}")
        if r["risk_factors"]:
            print(f"  risk_factors       : {r['risk_factors']}")
        if r["escalation_questions"]:
            print(f"  escalation Qs      :")
            for q in r["escalation_questions"]:
                print(f"    - {q}")
        print(f"  summary            : {r['summary']}")

    print("\n\n" + "="*65)
    print("  SUMMARY TABLE")
    print("="*65)
    print(f"  {'PR':<25} {'Conf':>6}  {'Expected':<16} {'Got':<18} {'OK':>5}  {'ms':>7}")
    print(f"  {'─'*25} {'─'*6}  {'─'*16} {'─'*18} {'─'*5}  {'─'*7}")
    expected = {"PR#1 — priority field": "human_approval", "PR#2 — login+sync": "escalate"}
    all_pass = True
    for r in results:
        exp = expected.get(r["pr"], "?")
        ok = "PASS" if r["route"] == exp else "FAIL"
        if ok == "FAIL": all_pass = False
        conf_str = f"{r['confidence']:.0%}" if r["confidence"] is not None else "N/A"
        print(f"  {r['pr']:<25} {conf_str:>6}  {exp:<16} {r['route'] or 'N/A':<18} {ok:>5}  {r['total_ms']:>7}")

    print()
    print("  " + ("All routing tests PASSED ✓" if all_pass else "ROUTING MISMATCH — check prompt/thresholds"))
    print("\n  Replay commands:")
    for r in results:
        print(f"    HITL_DB_PATH=hitl_perf_test.db python -m audit.replay --thread {r['thread_id']}")

    return results


if __name__ == "__main__":
    asyncio.run(main())

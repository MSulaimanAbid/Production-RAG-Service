"""
Agentic Web Search routing & latency evaluation runner.

Evaluates the 12 routing questions (q031-q042) in `backend/evals/golden_dataset.json`:
  - 5 document-answerable questions (agent MUST NOT call web_search)
  - 5 web-answerable questions (agent MUST call web_search)
  - 2 neither-answerable questions (agent MUST refuse)

Usage:
    python -m backend.evals.routing_eval
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from typing import Any

from backend.config import get_settings
from backend.generation import generate_answer
from backend.retrieval import retrieve_chunks

settings = get_settings()


async def run_routing_eval() -> dict[str, Any]:
    """Run routing accuracy and web-search latency benchmark on q031-q042."""
    dataset_path = Path("backend/evals/golden_dataset.json")
    with open(dataset_path, "r", encoding="utf-8") as f:
        golden_set = json.load(f)

    routing_items = [item for item in golden_set if "expected_route" in item]
    print(f"Running Agentic Web Search routing evaluation on {len(routing_items)} questions...")

    records: list[dict[str, Any]] = []
    doc_latencies: list[int] = []
    web_latencies: list[int] = []
    web_tool_latencies: list[int] = []
    correct_count = 0

    for idx, item in enumerate(routing_items, 1):
        q_id = item["id"]
        q_text = item["question"]
        expected_route = item["expected_route"]

        start = time.monotonic()
        chunks = await retrieve_chunks(
            question=q_text,
            top_k=5,
            similarity_threshold=settings.similarity_threshold,
        )
        ans = await generate_answer(question=q_text, chunks=chunks)
        total_ms = int((time.monotonic() - start) * 1000)

        actual_route = ans["source_type"]  # 'documents', 'web', or 'none'
        used_web = bool(ans["used_web_search"])
        web_tool_ms = int(ans.get("web_search_latency_ms", 0))

        # Decision correctness rules per Assignment 07:
        # - 'documents': must NOT search web and must answer from documents
        # - 'web': must search web and answer from web
        # - 'none': must refuse (answerable=False, source_type='none')
        if expected_route == "documents":
            is_correct = (not used_web) and ans["answerable"] and actual_route == "documents"
            doc_latencies.append(total_ms)
        elif expected_route == "web":
            is_correct = used_web and ans["answerable"] and actual_route == "web"
            web_latencies.append(total_ms)
            if web_tool_ms > 0:
                web_tool_latencies.append(web_tool_ms)
        else:  # 'none'
            is_correct = (not ans["answerable"]) and actual_route == "none"

        if is_correct:
            correct_count += 1

        status = "PASS" if is_correct else "FAIL"
        print(
            f"[{idx:02d}/{len(routing_items):02d}] {q_id} | expected={expected_route:<9} "
            f"actual={actual_route:<9} used_web={str(used_web):<5} "
            f"total={total_ms}ms (web={web_tool_ms}ms) -> {status}"
        )

        records.append({
            "id": q_id,
            "question": q_text,
            "expected_route": expected_route,
            "actual_route": actual_route,
            "used_web_search": used_web,
            "answerable": ans["answerable"],
            "correct": is_correct,
            "citation_count": len(ans["citations"]),
            "web_source_count": len(ans["web_sources"]),
            "total_latency_ms": total_ms,
            "web_search_latency_ms": web_tool_ms,
            "answer_preview": ans["answer"][:220],
        })

    routing_accuracy = (correct_count / len(routing_items)) * 100 if routing_items else 0.0
    avg_doc_ms = sum(doc_latencies) / len(doc_latencies) if doc_latencies else 0.0
    avg_web_ms = sum(web_latencies) / len(web_latencies) if web_latencies else 0.0
    avg_web_tool_ms = sum(web_tool_latencies) / len(web_tool_latencies) if web_tool_latencies else 0.0
    extra_latency_ms = max(0.0, avg_web_ms - avg_doc_ms)

    summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_questions": len(routing_items),
        "correct_decisions": correct_count,
        "routing_accuracy_pct": round(routing_accuracy, 2),
        "avg_doc_total_latency_ms": round(avg_doc_ms, 1),
        "avg_web_total_latency_ms": round(avg_web_ms, 1),
        "avg_web_tool_latency_ms": round(avg_web_tool_ms, 1),
        "extra_latency_ms": round(extra_latency_ms, 1),
        "records": records,
    }

    out_path = Path("backend/evals/results/web_routing_results.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("\n=== ROUTING SUMMARY ===")
    print(f"Routing Accuracy:        {correct_count}/{len(routing_items)} ({routing_accuracy:.1f}%)")
    print(f"Avg Doc Query Latency:   {avg_doc_ms:.1f} ms")
    print(f"Avg Web Query Latency:   {avg_web_ms:.1f} ms")
    print(f"Avg Web Tool Overhead:   {avg_web_tool_ms:.1f} ms (End-to-end extra: +{extra_latency_ms:.1f} ms)")
    return summary


if __name__ == "__main__":
    asyncio.run(run_routing_eval())

"""Paired passage-level evaluation of the local serving pipeline."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import time
from collections.abc import Collection
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from app.config import Settings
from app.generation.generator import GenerationResult
from app.ingestion.parser import parse_file
from app.locking import deadline
from app.models import Chunk, ScoredChunk
from app.retrieval.pipeline import RetrievalConfig
from app.service import Service

from eval.run_eval import corpus_digest, eval_settings, settings_summary

Record = dict[str, Any]
HELDOUT = Path(__file__).with_name("heldout.jsonl")


def normalized(text: str) -> str:
    return " ".join(text.split())


def evidence_map(case: Record, corpus: Path, chunks: Collection[Chunk]) -> list[Record]:
    evidence = []
    for item in case["evidence"]:
        path = corpus / item["path"]
        if not path.resolve().is_relative_to(corpus.resolve()):
            raise ValueError("evidence path outside corpus")
        doc = parse_file(path, corpus) if path.is_file() else None
        quote = normalized(item["quote"])
        if not quote:
            raise ValueError("empty evidence label")
        ids = [
            c.chunk_id for c in chunks if c.doc_path == item["path"] and quote in normalized(c.text)
        ]
        evidence.append({**item, "parsed": bool(doc and quote in normalized(doc.text)), "ids": ids})
    return evidence


def answer_record(result: GenerationResult, chunks: dict[str, Chunk]) -> Record:
    return {
        "status": result.status,
        "answer": result.answer,
        "citations": [
            {
                "id": c.chunk_id,
                "ref": c.reference_id,
                "path": c.doc_path,
                "text": chunks[c.chunk_id].text,
            }
            for c in result.citations
        ],
        "validation_error": result.parse_error,
    }


def trial(
    service: Service,
    config: RetrievalConfig,
    case: Record,
    evidence: list[Record],
    chunks: dict[str, Chunk],
) -> Record:
    stages: dict[str, Collection[str]] = {}
    started = time.perf_counter()
    try:
        with deadline(service.settings.request_timeout_seconds):
            retrieval = service.retriever.retrieve(case["question"], config)
            stages["candidates"] = retrieval.candidate_ids
            stages["ranked"] = [c.chunk_id for c in retrieval.chunks]
            result = service.generator.generate(case["question"], retrieval.chunks)
            stages["packed"] = result.packed_ids
            stages["cited"] = [c.chunk_id for c in result.citations]
            reply = answer_record(result, chunks)
    except Exception as exc:
        reply = {"status": "error", "error": type(exc).__name__, "answer": "", "citations": []}
    elapsed = round((time.perf_counter() - started) * 1000, 2)
    diagnostics = [
        {
            "path": item["path"],
            "quote": item["quote"],
            "parsed": item["parsed"],
            "indexed": bool(item["ids"]),
            **{
                name: bool(set(item["ids"]).intersection(stages[name])) if name in stages else None
                for name in ("candidates", "ranked", "packed", "cited")
            },
        }
        for item in evidence
    ]
    return {
        **reply,
        "latency_ms": elapsed,
        "evidence": diagnostics,
        "stage_ids": {k: list(v) for k, v in stages.items()},
    }


def gold_trial(service: Service, case: Record) -> Record:
    # The labeled passage is supplied even if ingestion lost it. Preserve the same
    # generation policy, context packing and citation validation as the serving arm.
    passages = [
        ScoredChunk(
            Chunk(
                f"gold-{i}", e["quote"], e["path"], e["path"], Path(e["path"]).stem, "Gold passage"
            ),
            1,
        )
        for i, e in enumerate(case["evidence"])
    ]
    try:
        with deadline(service.settings.request_timeout_seconds):
            result = service.generator.generate(case["question"], passages)
        return answer_record(result, {c.chunk_id: c.chunk for c in passages})
    except Exception as exc:
        return {"status": "error", "error": type(exc).__name__, "answer": "", "citations": []}


def comparison(service: Service, dataset: Path) -> Record:
    cases = [json.loads(line) for line in dataset.read_text().splitlines() if line.strip()]
    if not cases or len({q["id"] for q in cases}) != len(cases):
        raise ValueError("comparison requires unique labeled questions")
    settings = service.settings
    base = RetrievalConfig.from_settings(settings)
    configs = {
        "hybrid": replace(base, enable_hybrid=True, enable_rerank=False),
        "bm25": replace(base, bm25_only=True, enable_hybrid=False, enable_rerank=False),
        "dense": replace(base, enable_hybrid=False, enable_rerank=False),
        "hybrid_rerank": replace(base, enable_hybrid=True, enable_rerank=True),
    }
    serving = next((name for name, cfg in configs.items() if cfg == base), "serving")
    configs = {serving: base, **configs}
    chunks = {c.chunk_id: c for c in service.retriever.store.all_chunks()}
    rows = []
    names = list(configs)
    for i, case in enumerate(cases):
        evidence = evidence_map(case, settings.corpus_dir, chunks.values())
        # Rotate arm order to distribute model warm-up effects across the comparison.
        arms = {
            name: trial(service, configs[name], case, evidence, chunks)
            for name in names[i % len(names) :] + names[: i % len(names)]
        }
        rows.append(
            {**case, "arms": arms, "gold_context": gold_trial(service, case) if evidence else None}
        )
    revision_file = settings.corpus_dir / ".source.json"
    revision = json.loads(revision_file.read_text())["revision"] if revision_file.exists() else None
    return {
        "settings": {
            **settings_summary(settings),
            "prompt": settings.prompt_variant,
            "rrf_k": settings.rrf_k,
            "chunk_strategy": settings.chunk_strategy,
        },
        "corpus_revision": revision,
        "corpus_sha256": corpus_digest(settings.corpus_dir),
        "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
        "serving_arm": serving,
        "configs": {k: asdict(v) for k, v in configs.items()},
        "questions": rows,
    }


def outcome(answer: Record, answerable: bool) -> str:
    if answer["status"] in {"error", "generation_failed"}:
        return "Error"
    if answer["status"] != "answered":
        return "Missed answer" if answerable else "Appropriate abstention"
    if not answerable:
        return "Incorrect"
    review = answer.get("review")
    if review is None:
        return "Needs review"
    if type(review["correct"]) is not bool or type(review["supported"]) is not bool:
        raise ValueError("review requires boolean correct and supported fields")
    if not review["correct"]:
        return "Incorrect"
    return "Supported" if review["supported"] else "Unsupported"


def markdown(report: Record) -> str:
    settings = report["settings"]
    headings = [
        "Supported",
        "Incorrect",
        "Unsupported",
        "Appropriate abstention",
        "Missed answer",
        "Error",
        "Needs review",
    ]
    lines = [
        "# Held-out comparison",
        "",
        f"Chat `{settings['llm_provider']}/{settings['llm_model']}`. "
        f"Embeddings `{settings['embedding_provider']}/{settings['embedding_model']}`. "
        f"Prompt `{settings['prompt']}`. Serving arm `{report['serving_arm']}`.",
        "",
        f"Upstream revision `{report['corpus_revision'] or 'unrecorded'}`. "
        f"Corpus SHA-256 `{report['corpus_sha256']}`. "
        f"Dataset SHA-256 `{report['dataset_sha256']}`.",
        "",
        "| Arm | " + " | ".join(headings) + " | p50 ms | p95 ms |",
        "|---|" + "---:|" * (len(headings) + 2),
    ]
    for arm in report["configs"]:
        trials = [q["arms"][arm] for q in report["questions"]]
        counts = [outcome(q["arms"][arm], bool(q["evidence"])) for q in report["questions"]]
        times = sorted(t["latency_ms"] for t in trials)
        values = [str(counts.count(h)) for h in headings]
        values += [
            f"{statistics.median(times):.1f}",
            f"{times[math.ceil(0.95 * len(times)) - 1]:.1f}",
        ]
        lines.append(f"| {arm} | " + " | ".join(values) + " |")
    lines += [
        "",
        "Latency includes retrieval, packing, generation and validation in-process. "
        "It excludes indexing, HTTP and oracle runs.",
        "",
        "## Per-question evidence",
        "",
        "Each row tracks one labeled span. A dash means the stage was unavailable. "
        "Correctness and factual support require review of the served answer and cited text.",
        "",
        "| Question | Arm | Parsed | Indexed | Candidate | Ranked | Packed | Cited | "
        "Outcome | Gold context |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for q in report["questions"]:
        oracle = outcome(q["gold_context"], True) if q["gold_context"] else "—"
        for arm, run in q["arms"].items():
            for item in run["evidence"] or [{}]:
                cells = [
                    "—" if item.get(s) is None else "yes" if item[s] else "no"
                    for s in ("parsed", "indexed", "candidates", "ranked", "packed", "cited")
                ]
                lines.append(
                    "| "
                    + " | ".join([q["id"], arm, *cells, outcome(run, bool(q["evidence"])), oracle])
                    + " |"
                )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path("data/corpus"))
    parser.add_argument("--workdir", type=Path, default=Path("data/comparison"))
    parser.add_argument("--out", type=Path, default=Path("eval/reports/comparison.json"))
    parser.add_argument("--dataset", type=Path, default=HELDOUT)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--render", type=Path, help="render a reviewed comparison JSON")
    args = parser.parse_args()
    if args.render:
        args.render.with_suffix(".md").write_text(markdown(json.loads(args.render.read_text())))
        return
    provider = "fake" if args.offline else "ollama"
    if args.offline:
        settings = eval_settings(
            args.corpus, "fake", "hash", embedding_model="hash", llm_model="extractive-stub"
        )
    else:
        # Match make run-local, including dotenv retrieval and packing overrides.
        settings = Settings(
            corpus_dir=args.corpus,
            llm_provider="ollama",
            llm_model="qwen3.6:latest",
            embedding_provider="ollama",
            embedding_model="qwen3-embedding:0.6b",
            embedding_dim=1024,
            prompt_variant="grounded",
            ollama_url="http://127.0.0.1:11434",
        )
    settings = settings.model_copy(update={"index_dir": args.workdir / provider})
    service = Service(settings)
    try:
        service.ingest()
        report = comparison(service, args.dataset)
    finally:
        service.close()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    args.out.with_suffix(".md").write_text(markdown(report))
    if any(
        run["status"] in {"error", "generation_failed"}
        for q in report["questions"]
        for run in [*q["arms"].values(), q["gold_context"]]
        if run
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

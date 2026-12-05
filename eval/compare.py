"""Paired passage-level evaluation of the local serving pipeline."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import resource
import secrets
import statistics
import sys
import time
from collections.abc import Sequence
from dataclasses import asdict, replace
from pathlib import Path

from app.config import Settings
from app.generation.generator import GenerationResult
from app.locking import deadline, process_lock
from app.models import Chunk, ScoredChunk
from app.providers import RerankError
from app.reranker import LocalReranker
from app.retrieval.pipeline import RetrievalConfig
from app.retrieval.store import LocalVectorStore
from app.service import Service

from eval.benchmark import (
    ERRORS,
    STAGES,
    EvidenceResolver,
    Record,
    audit_splits,
    evidence_sets,
    is_answerable,
    load_cases,
    read_review,
    stable_digest,
)
from eval.ingestion import audit_ingestion
from eval.manifest import (
    archive_embedding_pin,
    file_sha256,
    run_manifest,
    runtime_metadata,
    verify_replay,
)
from eval.metrics import outcome as outcome
from eval.metrics import summarize
from eval.run_eval import corpus_digest, eval_settings, settings_summary

HELDOUT = Path(__file__).with_name("heldout.jsonl")


def _elapsed(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 2)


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
        "usage": {
            "input_tokens": result.usage_input_tokens or None,
            "output_tokens": result.usage_output_tokens or None,
            "cost_usd": None,
        },
    }


def trial(
    service: Service,
    config: RetrievalConfig,
    case: Record,
    evidence: list[Record],
    chunks: dict[str, Chunk],
    scorer: LocalReranker | None = None,
) -> Record:
    stages: dict[str, list[str]] = {}
    diagnostics: Record = {
        "stage_counts": {},
        "ranked_scores": None,
        "stage_latency_ms": dict.fromkeys(
            (
                "bm25",
                "dense",
                "fusion",
                "rerank",
                "retrieval",
                "packing",
                "generation",
                "verification",
            )
        ),
        "call_counts": dict.fromkeys(("embedding", "generation", "reranker", "verification")),
        "fallbacks": None,
    }
    started = time.perf_counter()
    phase = "retrieval"
    try:
        with deadline(service.settings.request_timeout_seconds):
            retrieval = service.retriever.retrieve(
                case["question"], config, capture_order=True, experimental_scorer=scorer
            )
            trace = retrieval.diagnostics
            stages.update(
                {stage: [item.id for item in hits] for stage, hits in trace.order.items()}
            )
            diagnostics["stage_order"] = {
                stage: [asdict(item) for item in hits] for stage, hits in trace.order.items()
            }
            diagnostics["stage_counts"] = retrieval.stages
            diagnostics["stage_latency_ms"].update(trace.latency_ms)
            diagnostics["stage_latency_ms"]["retrieval"] = retrieval.latency_ms
            diagnostics["call_counts"]["embedding"] = trace.embedding_calls
            diagnostics["call_counts"]["reranker"] = trace.rerank_calls
            diagnostics["fallbacks"] = [trace.fallback] if trace.fallback else []
            if scorer is not None and trace.rerank_calls:
                diagnostics["scorer"] = scorer.last_stats
            diagnostics["ranked_scores"] = [
                {
                    "id": item.chunk_id,
                    "rank": item.rank,
                    "score": item.score,
                    "bm25_score": item.bm25_score,
                    "vector_score": item.vector_score,
                    "rerank_score": item.rerank_score,
                }
                for item in retrieval.chunks
            ]
            phase = "generation"
            result = service.generator.generate(case["question"], retrieval.chunks)
            diagnostics["context"] = asdict(result.diagnostics)
            diagnostics["stage_latency_ms"].update(
                packing=result.diagnostics.packing_ms,
                generation=result.diagnostics.generation_ms,
                repair=result.diagnostics.repair_ms,
            )
            diagnostics["call_counts"]["generation"] = result.diagnostics.calls
            stages["packed"] = list(result.packed_ids)
            stages["cited"] = [c.chunk_id for c in result.citations]
            reply = answer_record(result, chunks)
    except Exception as exc:
        reply = {
            "status": "error",
            "error": type(exc).__name__,
            "error_stage": phase,
            "answer": "",
            "citations": [],
        }

    elapsed = _elapsed(started)
    coverage = []
    for span in evidence:
        available = {
            stage: bool(set(span["ids"]).intersection(ids)) for stage, ids in stages.items()
        }
        checkpoints = {
            "source": span["source"],
            "parsed": span["parsed"],
            "indexed": bool(span["ids"]),
            **dict.fromkeys(("candidates", "rerank_input", "ranked", "packed", "cited")),
            **available,
        }
        # BM25 and Dense are parallel contributors. A branch miss is not a loss
        # if the other branch keeps the passage in the fused order.
        loss = next(
            (
                name
                for name in (
                    "source",
                    "parsed",
                    "indexed",
                    "candidates",
                    "rerank_input",
                    "ranked",
                    "packed",
                    "cited",
                )
                if checkpoints[name] is False
                and not (name == "rerank_input" and diagnostics["fallbacks"])
            ),
            None,
        )
        coverage.append(
            {
                **span,
                **checkpoints,
                "first_loss": loss,
                **{stage: available.get(stage) for stage in STAGES},
            }
        )
    return {
        **reply,
        "latency_ms": elapsed,
        "evidence": coverage,
        "stage_ids": stages,
        "diagnostics": diagnostics,
    }


def gold_trial(service: Service, case: Record, group: Sequence[Record]) -> Record:
    # V1 uses actual resolved source text. Preserve supplied quotes for the legacy control.
    passages = [
        ScoredChunk(
            Chunk(
                f"gold-{i}",
                str(span.get("source_text", span["quote"])),
                span["path"],
                span["path"],
                Path(span["path"]).stem,
                "Gold passage",
                heading_path=tuple(span.get("heading") or ()),
            ),
            1,
        )
        for i, span in enumerate(group)
    ]
    try:
        with deadline(service.settings.request_timeout_seconds):
            result = service.generator.generate(case["question"], passages)
        return answer_record(result, {c.chunk_id: c.chunk for c in passages})
    except Exception as exc:
        return {"status": "error", "error": type(exc).__name__, "answer": "", "citations": []}


def comparison_configs(
    settings: Settings, *, neural: bool = False
) -> tuple[str, dict[str, RetrievalConfig]]:
    base = RetrievalConfig.from_settings(settings)
    configs = {
        "hybrid": replace(base, enable_hybrid=True, enable_rerank=False),
        "bm25": replace(base, bm25_only=True, enable_hybrid=False, enable_rerank=False),
        "dense": replace(base, enable_hybrid=False, enable_rerank=False),
        "hybrid_rerank": replace(base, enable_hybrid=True, enable_rerank=True),
    }
    serving = next((name for name, cfg in configs.items() if cfg == base), "serving")
    if neural:
        configs["hybrid_neural"] = configs["hybrid_rerank"]
    return serving, {serving: base, **configs}


def comparison(
    service: Service,
    dataset: Path,
    *,
    cases: list[Record] | None = None,
    manifest: Record | None = None,
    scorer: LocalReranker | None = None,
) -> Record:
    cases = load_cases(dataset) if cases is None else cases
    settings = service.settings
    serving, configs = comparison_configs(settings, neural=scorer is not None)
    chunks = {c.chunk_id: c for c in service.retriever.store.all_chunks()}
    resolver = EvidenceResolver(settings.corpus_dir, chunks.values())
    rows = []
    names = list(configs)
    for i, case in enumerate(cases):
        evidence = resolver.map(case)
        # Rotate arm order to distribute model warm-up effects across the comparison.
        order = names[i % len(names) :] + names[: i % len(names)]
        arms = {
            name: trial(
                service,
                configs[name],
                case,
                evidence,
                chunks,
                scorer if name == "hybrid_neural" else None,
            )
            for name in order
        }
        alternatives = evidence_sets(case, evidence)
        if "schema_version" in case:
            alternatives = [group for group in alternatives if all(s["parsed"] for s in group)]
        gold = gold_trial(service, case, alternatives[0]) if alternatives else None
        rows.append(
            {
                **case,
                "trial_order": order,
                "arms": arms,
                "gold_context": gold,
                "gold_context_set": [s["id"] for s in alternatives[0]]
                if gold and "schema_version" in case
                else None,
            }
        )
    return {
        "schema_version": 2,
        "manifest": manifest,
        "settings": {
            **settings_summary(settings),
            "prompt": settings.prompt_variant,
            "rrf_k": settings.rrf_k,
            "chunk_strategy": settings.chunk_strategy,
        },
        "corpus_revision": resolver.revision,
        "corpus_sha256": corpus_digest(settings.corpus_dir),
        "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
        "serving_arm": serving,
        "configs": {k: asdict(v) for k, v in configs.items()},
        "questions": rows,
    }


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
        counts = [outcome(q["arms"][arm], is_answerable(q), q) for q in report["questions"]]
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
        oracle = outcome(q["gold_context"], True, q) if q["gold_context"] else "—"
        for arm, run in q["arms"].items():
            for item in run["evidence"] or [{}]:
                cells = [
                    "—" if item.get(s) is None else "yes" if item[s] else "no"
                    for s in ("parsed", "indexed", "candidates", "ranked", "packed", "cited")
                ]
                lines.append(
                    "| "
                    + " | ".join([q["id"], arm, *cells, outcome(run, is_answerable(q), q), oracle])
                    + " |"
                )
    if report.get("schema_version") == 2:
        lines.extend(
            [
                "",
                "## Reviewed answer metrics",
                "",
                "| Arm | Fully supported | Answer reviews | Genuine abstention recall | "
                "False abstention | Errors |",
                "|---|---|---|---|---|---|",
            ]
        )
        for arm, metrics in summarize(report)["overall"].items():
            fields = [
                metrics["answer"][name]
                for name in (
                    "supported_answers",
                    "answer_review_coverage",
                    "abstention_recall",
                    "false_abstention",
                    "execution_failure",
                )
            ]
            display = [
                "—"
                if field["denominator"] == 0
                else f"{field['numerator']:g}/{field['denominator']}"
                for field in fields
            ]
            lines.append("| " + " | ".join([arm, *display]) + " |")
    return "\n".join(lines) + "\n"


def _write_json(path: Path, value: Record) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def export_review(report: Record, destination: Path) -> None:
    """Give reviewers answers and source excerpts without identifying evaluation arms."""
    if destination.exists() or destination.with_suffix(".key.json").exists():
        raise ValueError("review packet and key paths must be unused")
    entries = []
    mapping = {}
    for case in report["questions"]:
        answers = {**case["arms"], "gold_context": case["gold_context"]}
        for name, answer in answers.items():
            if not answer or answer["status"] != "answered":
                continue
            key = secrets.token_hex(16)
            mapping[key] = {"question": case["id"], "arm": name}
            entries.append(
                {
                    "key": key,
                    "question": case["question"],
                    "scope": case.get("scope", {}),
                    "language": case.get("language"),
                    "answerability": is_answerable(case),
                    "required_claims": case.get("required_claims", []),
                    "forbidden_claims": case.get("forbidden_claims", []),
                    "rubric": case.get("rubric", case.get("reference_answer")),
                    "answer": answer["answer"],
                    "citations": [
                        {key: citation[key] for key in ("ref", "path", "text")}
                        for citation in answer["citations"]
                    ],
                }
            )
    random.SystemRandom().shuffle(entries)
    _write_json(destination, {"schema_version": 1, "entries": entries})
    mapping_file = destination.with_suffix(".key.json")
    with open(mapping_file, "x", encoding="utf-8", opener=_private_file) as stream:
        json.dump(
            {"schema_version": 1, "report_sha256": stable_digest(report), "mapping": mapping},
            stream,
            indent=2,
        )
        stream.write("\n")


def _private_file(path: str, flags: int) -> int:
    return os.open(path, flags, 0o600)


def apply_reviews(report: Record, labels: Record, key: Record) -> None:
    if key["report_sha256"] != stable_digest(report):
        raise ValueError("review key does not match the raw report")
    cases = {case["id"]: case for case in report["questions"]}
    seen = set()
    for entry in labels["entries"]:
        token = entry["key"]
        if token in seen or token not in key["mapping"]:
            raise ValueError("duplicate or unknown review key")
        seen.add(token)
        target = key["mapping"][token]
        case = cases[target["question"]]
        arm = target["arm"]
        answer = case["gold_context"] if arm == "gold_context" else case["arms"][arm]
        answer["review"] = entry["review"]
        if read_review(case, answer) is None:
            raise ValueError("review packet imports require versioned answer review data")


def audit_datasets(paths: list[Path], corpus: Path, *, require_reviewed: bool) -> Record:
    splits = audit_splits(
        paths,
        [HELDOUT, HELDOUT.with_name("dataset.jsonl"), HELDOUT.with_name("smoke_dataset.jsonl")],
    )
    resolver = EvidenceResolver(corpus)
    output: Record = {}
    for split, cases in splits.items():
        failures = [
            {"id": case["id"], "span": span["id"], "reason": span["resolution"]}
            for case in cases
            for span in resolver.map(case)
            if not span["parsed"]
        ]
        approved = sum(case["label_review"]["status"] == "approved" for case in cases)
        output[split] = {
            "questions": len(cases),
            "groups": len({case["group_id"] for case in cases}),
            "approved": approved,
            "unresolved": failures,
            "slices": {
                tag: sum(tag in case["tags"] for case in cases)
                for tag in sorted({tag for case in cases for tag in case["tags"]})
            },
        }
        if require_reviewed and approved != len(cases):
            raise ValueError(f"{split} split still contains draft labels")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path("data/corpus"))
    parser.add_argument("--workdir", type=Path, default=Path("data/comparison"))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--dataset", type=Path, default=HELDOUT)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--render", type=Path, help="render a reviewed comparison JSON")
    parser.add_argument("--replay", type=Path, help="verify identity against a prior comparison")
    parser.add_argument(
        "--reuse-archive-sha256", help="compare an exact existing scratch archive without ingestion"
    )
    parser.add_argument(
        "--neural-model", type=Path, help="local pinned model snapshot for a fifth comparison arm"
    )
    parser.add_argument(
        "--neural-python", type=Path, help="interpreter for the isolated neural scorer"
    )
    parser.add_argument("--neural-batch-size", type=int, default=4, choices=[1, 4, 8])
    parser.add_argument(
        "--probe-neural",
        nargs="+",
        metavar="CASE_ID",
        help="measure development scoring without generation",
    )
    parser.add_argument("--expected-dataset-sha256", help="required for a frozen test split")
    parser.add_argument(
        "--audit-datasets", type=Path, nargs="+", help="check labels without inference"
    )
    parser.add_argument(
        "--audit-ingestion",
        type=Path,
        nargs="+",
        metavar="DATASET",
        help="verify release evidence and inventory against a published scratch index",
    )
    parser.add_argument(
        "--previous-index", type=Path, help="prior archive directory for ingestion audit"
    )
    parser.add_argument(
        "--include-gaps", type=Path, help="pinned missing-include dispositions for ingestion audit"
    )
    parser.add_argument("--require-reviewed", action="store_true")
    parser.add_argument("--blind-review", type=Path, help="export a blinded packet from a report")
    parser.add_argument("--apply-review", type=Path, help="import packet reviews with --render")
    parser.add_argument("--review-key", type=Path, help="private arm mapping for --apply-review")
    args = parser.parse_args()
    try:
        if args.audit_ingestion:
            if (
                args.audit_datasets
                or args.blind_review
                or args.render
                or args.replay
                or args.apply_review
                or args.review_key
            ):
                raise ValueError("ingestion audit is a standalone mode")
            run_ingestion_audit(args)
            return
        if args.previous_index or args.include_gaps:
            raise ValueError("--previous-index and --include-gaps require --audit-ingestion")
        if args.audit_datasets:
            audit = audit_datasets(
                args.audit_datasets, args.corpus, require_reviewed=args.require_reviewed
            )
            print(json.dumps(audit, indent=2))
            if any(info["unresolved"] for info in audit.values()):
                raise SystemExit(1)
            return
        if args.blind_review:
            if not args.out:
                raise ValueError("blinded export requires --out")
            export_review(json.loads(args.blind_review.read_text()), args.out)
            return
        if args.render:
            report = json.loads(args.render.read_text())
            destination = args.render
            if args.apply_review:
                if (
                    not args.review_key
                    or not args.out
                    or args.out.resolve() == args.render.resolve()
                ):
                    raise ValueError("review import requires --review-key and a separate --out")
                apply_reviews(
                    report,
                    json.loads(args.apply_review.read_text()),
                    json.loads(args.review_key.read_text()),
                )
                report["metrics"] = summarize(report)
                _write_json(args.out, report)
                destination = args.out
            destination.with_suffix(".md").write_text(markdown(report), encoding="utf-8")
            return
        if args.apply_review or args.review_key:
            raise ValueError("review import requires --render")
        if bool(args.neural_model) != bool(args.neural_python):
            raise ValueError("the neural arm requires both --neural-model and --neural-python")
        if args.neural_model and (not args.reuse_archive_sha256 or args.replay):
            raise ValueError("the neural trial requires --reuse-archive-sha256")
        if args.probe_neural and not args.neural_model:
            raise ValueError("--probe-neural requires an experimental scorer")
        digest = file_sha256(args.dataset)
        cases = load_cases(args.dataset, require_reviewed=args.require_reviewed)
        if file_sha256(args.dataset) != digest:
            raise ValueError("dataset changed while its labels were being loaded")
        if args.expected_dataset_sha256 and digest != args.expected_dataset_sha256:
            raise ValueError("dataset digest does not match the frozen split")
        if args.neural_model and any(case.get("split") == "test" for case in cases):
            raise ValueError("the M4 neural trial uses development, validation or historic cases")
        if args.probe_neural:
            by_id = {case["id"]: case for case in cases if case.get("split") == "dev"}
            if any(case_id not in by_id for case_id in args.probe_neural):
                raise ValueError("scorer probing requires development case IDs")
            cases = [by_id[case_id] for case_id in args.probe_neural]
        if any(case.get("split") == "test" for case in cases) and (
            not args.expected_dataset_sha256
            or not args.require_reviewed
            or any(case.get("split") != "test" for case in cases)
        ):
            raise ValueError("test execution requires one frozen test split and reviewed labels")
        args.out = args.out or Path("eval/reports/comparison.json")
        if args.out.resolve() == args.dataset.resolve():
            raise ValueError("comparison output must be separate from the dataset")
        run_comparison(args, cases)
    except ValueError as exc:
        parser.error(str(exc))


def configured_index_dir(fallback: Path) -> Path:
    try:
        return Settings().index_dir.resolve()
    except ValueError:
        # Offline controls use their own valid settings even if local serving is misconfigured.
        return fallback.resolve()


def scratch_settings(args: argparse.Namespace) -> Settings:
    provider = "fake" if args.offline else "ollama"
    if args.offline:
        settings = eval_settings(
            args.corpus, "fake", "hash", embedding_model="hash", llm_model="extractive-stub"
        )
    else:
        # Match local retrieval overrides, with a scratch local vector store.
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
    scratch = (args.workdir / provider).resolve()
    active = (
        configured_index_dir(settings.index_dir) if args.offline else settings.index_dir.resolve()
    )
    corpus = settings.corpus_dir.resolve()
    if scratch.is_relative_to(active) or active.is_relative_to(scratch):
        raise ValueError("comparison workdir must be separate from the configured serving index")
    if scratch.is_relative_to(corpus) or corpus.is_relative_to(scratch):
        raise ValueError("comparison workdir must be separate from the corpus")
    if settings.vector_store != "local":
        raise ValueError("set RAG_VECTOR_STORE=local to run on an isolated comparison index")
    return settings.model_copy(update={"index_dir": scratch})


def run_ingestion_audit(args: argparse.Namespace) -> None:
    settings = scratch_settings(args)
    if args.out:
        out = args.out.resolve()
        inputs = [*args.audit_ingestion, *([args.include_gaps] if args.include_gaps else [])]
        archives = [settings.index_dir, configured_index_dir(Path("data/index"))]
        if args.previous_index:
            archives.append(args.previous_index.resolve())
        if any(out == path.resolve() for path in inputs) or any(
            out.is_relative_to(path) for path in [settings.corpus_dir.resolve(), *archives]
        ):
            raise ValueError("ingestion audit output must be separate from input data and indexes")
    report = audit_ingestion(
        settings,
        args.audit_ingestion,
        previous_dir=args.previous_index,
        gaps_path=args.include_gaps,
    )
    if args.out:
        _write_json(args.out, report)
        print(json.dumps({"passed": report["passed"], "counts": report["counts"]}, indent=2))
    else:
        print(json.dumps(report, indent=2))
    if not report["passed"]:
        raise SystemExit(1)


def run_comparison(args: argparse.Namespace, cases: list[Record]) -> None:
    settings = scratch_settings(args)
    scratch = settings.index_dir
    if args.reuse_archive_sha256:
        protected = (
            scratch,
            settings.corpus_dir.resolve(),
            configured_index_dir(Path("data/index")),
        )
        outputs = (args.out,) if args.probe_neural else (args.out, args.out.with_suffix(".md"))
        if any(output.resolve().is_relative_to(path) for output in outputs for path in protected):
            raise ValueError("comparison outputs must be separate from input corpora and indexes")
    with process_lock(scratch.with_name(scratch.name + ".comparison.lock")):
        report = compare_snapshot(settings, args, cases)
    _write_json(args.out, report)
    if args.probe_neural:
        return
    args.out.with_suffix(".md").write_text(markdown(report), encoding="utf-8")
    if any(
        run["status"] in ERRORS
        for q in report["questions"]
        for run in [*q["arms"].values(), q["gold_context"]]
        if run
    ):
        raise SystemExit(1)


def compare_snapshot(settings: Settings, args: argparse.Namespace, cases: list[Record]) -> Record:
    scratch = settings.index_dir
    archive = scratch / "index.npz"
    if args.reuse_archive_sha256 and file_sha256(archive) != args.reuse_archive_sha256:
        raise ValueError("scratch archive digest does not match --reuse-archive-sha256")
    existed = archive.is_file()
    before = runtime_metadata(settings)
    known_pin = archive_embedding_pin(settings, before)
    service = Service(settings)
    scorer = None
    try:
        if not args.replay and not args.reuse_archive_sha256:
            service.ingest()
        runtime = runtime_metadata(settings) if not args.offline else before
        if before["models"] != runtime["models"]:
            raise ValueError("Ollama model identity changed during index preparation")
        if settings.embedding_provider == "ollama" and args.reuse_archive_sha256 and not known_pin:
            raise ValueError("the existing Ollama archive requires a matching embedding pin")
        if settings.embedding_provider == "ollama" and not (
            args.replay or args.reuse_archive_sha256
        ):
            known_pin = archive_embedding_pin(
                settings, runtime, fresh=not existed or bool(known_pin)
            )
        store = service.retriever.store
        if args.reuse_archive_sha256 and (
            not isinstance(store, LocalVectorStore)
            or not store.generation
            or store.fingerprint != settings.ingestion_fingerprint()
        ):
            raise ValueError("existing archive is incompatible with effective ingestion settings")
        serving, configs = comparison_configs(settings, neural=bool(args.neural_model))
        if args.neural_model:
            config = configs["hybrid_neural"]
            if (
                config.vector_candidates,
                config.bm25_candidates,
                config.rerank_candidates,
                config.top_k,
            ) != (20, 20, 20, 5):
                raise ValueError(
                    "M4 trial requires 20 candidates per branch, 20 scored and final five"
                )
            scorer = LocalReranker(args.neural_python, args.neural_model, args.neural_batch_size)
            try:
                scorer.start()
            except RerankError as exc:
                scorer.identity["startup_failure"] = str(exc)
        manifest = run_manifest(
            service,
            args.dataset,
            cases,
            ["python", "-m", "eval.compare", *sys.argv[1:]],
            serving,
            configs,
            runtime=runtime,
            archive_embedding_digest=known_pin,
        )
        if args.replay:
            prior_report = json.loads(args.replay.read_text())
            verify_replay(prior_report.get("manifest") or {}, manifest)
        if scorer is not None:
            manifest["identity"]["experimental_scorer"] = scorer.identity
        if args.probe_neural and scorer is not None:
            rows = []
            for case in cases:
                result = service.retriever.retrieve(
                    case["question"],
                    configs["hybrid_neural"],
                    capture_order=True,
                    experimental_scorer=scorer,
                )
                rows.append(
                    {
                        "id": case["id"],
                        "ranked": [chunk.chunk_id for chunk in result.chunks],
                        "pool": [
                            item.id for item in result.diagnostics.order.get("rerank_input", ())
                        ],
                        "score_ms": result.diagnostics.latency_ms.get("rerank"),
                        "fallback": result.diagnostics.fallback,
                        "scorer": scorer.last_stats,
                    }
                )
            if file_sha256(archive) != manifest["identity"]["index_sha256"]:
                raise ValueError("scratch archive changed while probing the scorer")
            if not args.offline and runtime_metadata(settings)["models"] != runtime["models"]:
                raise ValueError("Ollama model identity changed while probing the scorer")
            return {"manifest": manifest, "probes": rows}
        report = comparison(service, args.dataset, cases=cases, manifest=manifest, scorer=scorer)
        identity = manifest["identity"]
        if (
            identity["index_sha256"] != file_sha256(archive)
            or identity["dataset_sha256"] != report["dataset_sha256"]
            or identity["corpus_sha256"] != report["corpus_sha256"]
        ):
            raise ValueError("comparison inputs changed while trials were running")
        if not args.offline:
            after = runtime_metadata(settings)
            if runtime["models"] != after["models"] or runtime["version"] != after["version"]:
                raise ValueError("Ollama runtime identity changed while trials were running")
        report["resources"] = {
            "process_peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            * (1 if sys.platform == "darwin" else 1024),
            "index_archive_bytes": archive.stat().st_size if archive.is_file() else None,
            "accelerator_peak_bytes": None,
        }
        report["metrics"] = summarize(report)
        return report
    finally:
        try:
            if scorer is not None:
                scorer.close()
        finally:
            service.close()


if __name__ == "__main__":
    main()

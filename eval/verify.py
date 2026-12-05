"""Run experimental shadow verification and policy on recorded M4 answers."""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict
from pathlib import Path

from app.config import Settings
from app.generation.generator import GenerationResult, parse_response
from app.generation.verification import (
    INPUT_BYTES,
    MAX_CLAIMS,
    MAX_SPANS,
    OUTPUT_TOKENS,
    TIMEOUT_SECONDS,
    check_claims,
    trial_policy,
    verify_claims,
)
from app.models import ScoredChunk
from app.providers import OllamaLLM, ProviderError
from app.retrieval.store import LocalVectorStore

from eval.benchmark import Record
from eval.manifest import file_sha256, model_digest, runtime_metadata


def replay_answers(
    report: Record, store: LocalVectorStore, llm: OllamaLLM, arms: list[str]
) -> list[Record]:
    chunks = {chunk.chunk_id: chunk for chunk in store.all_chunks()}
    rows = []
    for case in report["questions"]:
        for arm in arms:
            reply = case["arms"][arm]
            entry = {"case_id": case["id"], "arm": arm, "incumbent_status": reply["status"]}
            rows.append(entry)
            if reply["status"] != "answered":
                continue
            packed = reply["stage_ids"]["packed"]
            lookup = {
                f"c{i}": ScoredChunk(chunks[chunk_id], 0)
                for i, chunk_id in enumerate(packed, start=1)
            }
            for citation in reply["citations"]:
                chunk = lookup[citation["ref"]].chunk
                if (chunk.chunk_id, chunk.doc_path, chunk.text) != (
                    citation["id"],
                    citation["path"],
                    citation["text"],
                ):
                    raise ValueError("recorded citations do not match exact packed evidence")
            original, error = parse_response(
                json.dumps(
                    {
                        "found": True,
                        "answer": reply["answer"],
                        "citations": [c["ref"] for c in reply["citations"]],
                    }
                ),
                lookup,
                report["settings"]["prompt"],
            )
            if error or original.answer != reply["answer"]:
                raise ValueError("recorded answer failed citation replay")
            original.packed_ids = tuple(packed)
            heuristic = check_claims(case["question"], original, lookup)
            shadow = verify_claims(llm, case["question"], original, lookup)
            candidate, action = trial_policy(original, lookup, shadow)
            entry.update(
                deterministic=asdict(heuristic),
                shadow=asdict(shadow),
                policy=action,
                candidate=_answer(candidate),
                incumbent_answer=original.answer,
            )
    return rows


def _answer(result: GenerationResult) -> Record:
    return {
        "status": result.status,
        "answer": result.answer,
        "citations": [asdict(citation) for citation in result.citations],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--arm", action="append", required=True)
    parser.add_argument(
        "--verifier-model", help="installed local verifier distinct from the generator"
    )
    parser.add_argument("--verifier-digest", help="required digest for an alternate verifier")
    parser.add_argument(
        "--warmup", action="store_true", help="measure a separate synthetic warm-up"
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.resolve() == args.report.resolve() or args.out.resolve().is_relative_to(
        args.index.resolve()
    ):
        parser.error("report output must be separate from the input report and index")
    report_sha = file_sha256(args.report)
    archive = args.index / "index.npz"
    archive_sha = file_sha256(archive)
    report = json.loads(args.report.read_text())
    if any(case.get("split") == "test" for case in report["questions"]):
        parser.error("the protected test split is reserved for M6")
    if any(arm not in report["configs"] for arm in args.arm) or len(set(args.arm)) != len(args.arm):
        parser.error("select unique arms from the source report")
    identity = report["manifest"]["identity"]
    if not archive_sha or archive_sha != identity["index_sha256"]:
        parser.error("index must match the comparison archive digest")
    if (
        report["settings"]["llm_provider"] != "ollama"
        or report["settings"]["embedding_provider"] != "ollama"
    ):
        parser.error("shadow comparison requires the recorded local Ollama controls")
    store = LocalVectorStore(
        args.index,
        report["settings"]["embedding_dim"],
        f"ollama:{report['settings']['embedding_model']}",
    )
    store.load()
    if store.generation != identity["generation"] or store.load_error:
        parser.error("invalid comparison archive generation")
    model = report["settings"]["llm_model"]
    settings = Settings(
        llm_provider="ollama",
        llm_model=model,
        embedding_provider="ollama",
        embedding_model=report["settings"]["embedding_model"],
        ollama_url="http://127.0.0.1:11434",
    )
    runtime = runtime_metadata(settings)
    if runtime["models"] != identity["runtime"]["models"]:
        parser.error("Ollama model digests must match the recorded control identity")
    if bool(args.verifier_model) != bool(args.verifier_digest):
        parser.error("an alternate verifier requires both model and digest")
    verifier_settings = settings.model_copy(update={"llm_model": args.verifier_model or model})
    verifier_runtime = runtime_metadata(verifier_settings) if args.verifier_model else runtime
    if (
        args.verifier_model
        and model_digest(verifier_runtime, args.verifier_model) != args.verifier_digest
    ):
        parser.error("alternate verifier does not match the pinned digest")
    llm = OllamaLLM(verifier_settings.llm_model, settings.ollama_url, INPUT_BYTES)
    warmup: Record | None = None
    if args.warmup:
        started = time.perf_counter()
        try:
            _, input_tokens, output_tokens = llm.complete(
                system="Return {}.", user="JSON.", max_tokens=16
            )
            warmup = {
                "input_bytes": 15,
                "input_tokens_including_template": input_tokens,
                "output_tokens": output_tokens,
            }
        except ProviderError:
            warmup = {"error": "provider"}
        warmup["latency_ms"] = (time.perf_counter() - started) * 1000
    rows = replay_answers(report, store, llm, args.arm)
    if (
        file_sha256(archive) != archive_sha
        or file_sha256(args.report) != report_sha
        or runtime_metadata(settings)["models"] != runtime["models"]
        or runtime_metadata(verifier_settings)["models"] != verifier_runtime["models"]
    ):
        parser.error("comparison inputs changed during verification")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    meta = {
        "input_sha256": report_sha,
        "archive_sha256": archive_sha,
        "generation": store.generation,
        "dataset_sha256": report["dataset_sha256"],
        "runtime": runtime,
        "verifier_model": verifier_settings.llm_model,
        "verifier_runtime": verifier_runtime,
        "warmup": warmup,
        "input_bytes_limit": INPUT_BYTES,
        "output_token_limit": OUTPUT_TOKENS,
        "max_claims": MAX_CLAIMS,
        "max_spans_per_claim": MAX_SPANS,
        "deadline_s": TIMEOUT_SECONDS,
    }
    args.out.write_text(
        json.dumps({"manifest": meta, "rows": rows}, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()

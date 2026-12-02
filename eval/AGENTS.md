# Evaluation rules

- Use [run_eval.py](run_eval.py) for deterministic hash/fake evaluation. Settings are pinned independently of dotenv. Use [compare.py](compare.py) for the four retrieval arms, passage diagnostics and gold-context controls. Comparison defaults to Ollama. Pass `--offline` for hash/fake.
- Keep [heldout.jsonl](heldout.jsonl) as the historical eight-question regression set. The [original benchmark](dataset.jsonl) and [CI smoke fixtures](smoke_dataset.jsonl) serve different purposes. Keep any new test split frozen and group related questions before splitting.
- Record the corpus revision and digest, dataset digest, model tags and resolved digests when available, runtime, configuration, commands, and outcome. Keep paired comparisons on the same corpus and generator. Mark results as offline or live and record unavailable metadata.
- Trace each labeled passage from source to prompt. Accept independently valid alternative citations during manual review. A missed labeled passage and a supported answer can coexist.
- Judge correctness and citation support separately. A valid citation ID only identifies a source. Keep model errors separate from abstentions and include denominators. With very few requests, report individual slow calls alongside the median.
- Keep scratch indexes and raw reports in ignored or temporary paths. See the [baseline runbook](../docs/development.md#rerun-the-corrected-corpus-baseline) for setup, grading and report rendering.

# Modernization plan rules

Apply these rules when editing this roadmap or executing one of its modules.
Follow the [repository guide](../AGENTS.md) for ordinary development.

- Start with the [plan index](README.md), [decision register](00-decisions.md), and the relevant module. Check current code and completed work before implementing any listed action.
- Use one module or experiment at a time. Review its dependency, acceptance gate, and rollback path before starting. Keep the serving default until a comparison supports changing it.
- Treat experiments marked conditional as work to consider when their documented trigger is met. Keep the comparison corpus, generator, and budget fixed unless they are the variable under test. Tune on validation and keep the final test split untouched.
- Update the module status using commands actually run, corpus and model identifiers, measured outcomes, limitations, and the rollback point. A blocked live run leaves its gate open.
- Preserve the docs-only scope. Private-data ingestion and hosted inference require separate authorization under the repository rules.

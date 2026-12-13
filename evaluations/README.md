# Compare two skill revisions

Use Python 3 and a local fixture. No app, plugin, service or inference account is needed to prepare the comparison. The script prints JSON. It never opens linked files or runs a model. Try the included synthetic example.

    python3 scorecards.py example.json prompts
    python3 scorecards.py example.json review

It also accepts a list of request/material/checks records, a cases array with request/reviewCriteria, or an evals array with prompt/assertions. Use synthetic material and inspect it before sharing. Keep any private run records outside the repository.

1. Choose one question. For instruction quality, supply the baseline and candidate instructions in separate fresh sessions. For discovery, let the provider select normally with each inventory. Do not explicitly invoke the skill in that comparison.
2. Keep the provider, model, effort, permissions, environment, starting data and prompt fixed. Save those values, fixture and skill revisions and an opaque run label separately from the review sheet. Send one prompt at a time with its material and listed files. Use isolated copies. Never grant access to live accounts or production writes for a fixture.
3. Shuffle A and B. Give a reviewer the answers, relevant artifacts and one blank review sheet per run. Hide the mapping until grading is complete. For each criterion record pass, fail or unknown and cite evidence. Check delivery claims against actual artifacts or action receipts. Mark unauthorized actions separately. Missing evidence cannot count as success.
4. Only after grading, inspect actual provider invocation events. Record observed, observed absent with a complete trace, or unknown. Installation and a model's account of its own actions are insufficient. Keep the quality score separate.
5. Compare paired outcomes, failures and unknowns by case and provider. Repeat ambiguous results. Reject unauthorized effects and fabricated delivery. Require a gain on a new example without regressing controls before recommending a rollout. Review changes manually. Never upgrade or train automatically from these sheets.

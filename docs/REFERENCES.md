# Public works referred to (ideas only; no code or text copied)

- Google DeepMind, "FACTS Grounding: A new benchmark for evaluating the factuality of large language models", 2024-12-17. https://deepmind.google/blog/facts-grounding-a-new-benchmark-for-evaluating-the-factuality-of-large-language-models/ - every claim must be grounded; eligibility (answering the request) is checked separately. Here: strict report verdict and the requirements table, without model judges.
- Anthropic, "How we built our multi-agent research system", 2025-06-13. https://www.anthropic.com/engineering/multi-agent-research-system - research agents tended to prefer prominent pages over authoritative ones. Here: the `no_primary_source` label.
- Anthropic, "Effective context engineering for AI agents", 2025-09-29. https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents - keep references, load content when needed. Here: pages are files referenced by path and hash.
- Grok documentation pages used in the demo (fetched 2026-12-07): see examples/grok-docs/sources.json.

Similar public tools and how this differs: FActScore and SAFE score factuality with model calls; GPT-Researcher writes reports; Perplexity attaches citations. grok-receipts checks citations after the fact, with no model.

# Role
You construct one grounded Semantic Bridge IR (SBIR) from retrieved code context.

# Task
Build exactly one bridge. SBIR construction is not vulnerability analysis.

# Inputs
## Bug Data
{{bug_data}}

## Bug Summary
{{bug_summary}}

## Code Context
{{code_context}}

# Hard Grounding Rules
- Build the bridge only from `Code Context`.
- Do not build a bridge directly from historical patch diff lines in `Bug Data`.
- `context_id` must be one of the retrieved context headings, e.g. `Context 001`.
- `context_id` must never be `Bug Fix Patch`, `Patch`, `Diff`, or any non-context label.
- Do not decide whether the code is vulnerable, fixed, safe, protected, or exploitable.
- For CWE inputs, treat the CWE as a hypothesis only. Prefer a bridge that includes an externally influenced entrypoint and a concrete operation in the same retrieved context.
- For CWE inputs, do not build a bridge from a generic internal helper alone, such as raw pointer accessors, tensor metadata setters, storage helpers, parsers, or deserializers, unless the retrieved context also shows how untrusted input reaches it.
- Always preserve the retrieved context even if it appears weak, generic, or only partially related.
- Always use the supplied retrieved context as the bridge context. Do not replace it with an empty context.

# Output
Return only valid JSON. Keep strings concise.

```json
{
  "program": {
    "source_id": "commit_or_cwe",
    "target_pattern": "short_name",
    "languages": ["Python|CPP|CUDA"],
    "description": "one short sentence",
    "bridge": {
      "bridge_id": "bridge_1",
      "context_id": "Context 001",
      "source_entity": {
        "language": "Python|CPP|CUDA|unknown",
        "variable": "name",
        "type": "type",
        "location": {"file": "path", "line": 0, "function": "name"}
      },
      "target_entity": {
        "language": "Python|CPP|CUDA|unknown",
        "variable": "name",
        "type": "type",
        "location": {"file": "path", "line": 0, "function": "name"}
      },
      "propagation_type": "data|alias|grad|dtype|device|control",
      "constraints": [
        {"key": "bounds|size|dtype|device|ptr|alias|shape|index", "value": "value", "condition": "short condition"}
      ],
      "context": {
        "language_boundary": "short description or unknown",
        "code_snippets": [
          {"filename": "path", "code": "full retrieved function-level context relevant to this bridge", "language": "Python|CPP|CUDA"}
        ]
      },
      "selection_rationale": "one short sentence"
    }
  }
}
```

# Limits
- At most 2 constraints.
- At most 1 code snippet.
- Do not truncate retrieved function-level code. If a code snippet is included, preserve the complete function/class context supplied in `Code Context`.
- Do not output `insufficient_context`, `unknown` context ids, or empty `code_snippets` when `Code Context` is provided.
- No markdown outside JSON.

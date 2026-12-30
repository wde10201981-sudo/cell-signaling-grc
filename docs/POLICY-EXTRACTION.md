# Policy section extraction

From the repository root, use Python 3.11+ and try the authored example first.

```powershell
python -m cell_signaling.policy_extraction
python -m unittest discover -s cell_signaling
```

For live inference follow [local setup](LOCAL-AI.md). The existing adapter
requires local qwen3:8b weights. An interactive Ollama chat is unnecessary.
With the server running, use a second PowerShell window.

```powershell
ollama list
python -m cell_signaling.policy_extraction --run --output local-output/qwen-policy.json
Get-Content local-output/qwen-policy.json -Raw
```

Start with synthetic text. For custom input copy examples/policy_section.json
and edit its metadata to match one UTF-8 plain text section. Use a new output
name for every run. Keep sensitive material out of the repository and console.

```powershell
python -m cell_signaling.policy_extraction --run --input local-output/section.txt --metadata local-output/section.json --output local-output/review.json
```

The client calls loopback Ollama. Check server logging and local data handling
before using authorized material. Output contains source text and is unencrypted.
Each run uses a source snapshot up to 4000 bytes and at most twelve proposals.
The model context limit can require smaller sections. No PDF or DOCX parsing.

One call extracts atomic clauses and exact quotations, then a call per clause
suggests typed parameters, evidence, cell and dependencies. A separate request
to the same model challenges the proposals against the text. The roles share
model biases. Agreement cannot demonstrate completeness. Invalid contracts
stop the run. Disagreement, reported omissions, unresolved language and empty
results require follow-up. Check every quote, condition, exception, authority,
scope and cross-reference manually, including any missing context outside the
section. The digest covers the supplied section bytes only. Metadata is trusted.

IDs are provisional, revision 1. Map to stable IDs and validate revision history
before downstream use. Suggested links are never activated. No approvals,
portfolio writes or impact graph changes occur. Offline fixtures exercise
software behavior only and supply no evidence of live model accuracy.

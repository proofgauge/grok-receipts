# Receipts for demo-grok-docs-2026-12-07

- Verdict: **needs_fix**
- Claim match rate (excluding declared 'not found'): 70%
- Counts: match=7, mismatch=2, not_found=1, unverifiable=1
- Normalization rules: v1

## Needs fixing
- claim C4: mismatch
- claim C5: mismatch
- claim C10: unverifiable

## Requirements
| id | question | answered | claims | labels |
|---|---|---|---|---|
| R1 | Is Auto Review on by default? | yes | C1 |  |
| R2 | Does an approval reverse completed work? | yes | C2 |  |
| R3 | How long can Teach a task record? | yes | C3, C4 |  |
| R4 | Is the Grok Build sandbox on by default? | yes | C5 |  |
| R5 | Which events does failClosed apply to? | yes | C6 |  |
| R6 | Do subagents share the parent's context? | yes | C7, C8 |  |
| R7 | Where is sandbox child-network blocking enforced? | yes | C9 |  |
| R8 | Are skills shared across Bots? | yes | C10 |  |
| R9 | What is the monthly price of Grok Bot? | yes | C11 | answered_as_not_found |

## Claims
| id | result | tier | source | checks |
|---|---|---|---|---|
| C1 | OK | primary | https://docs.grok.com/grok-bot/approvals-security-and-privacy | quote=match |
| C2 | OK | primary | https://docs.grok.com/grok-bot/approvals-security-and-privacy | quote=match |
| C3 | OK | primary | https://docs.grok.com/grok-bot/skills-routines-and-automations | quote=match |
| C4 | MISMATCH | primary | https://docs.grok.com/grok-bot/skills-routines-and-automations | number(page)=mismatch |
| C5 | MISMATCH | primary | https://docs.grok.com/build/features/sandbox | quote=mismatch |
| C6 | OK | primary | https://docs.grok.com/build/features/hooks | quote=match |
| C7 | OK | primary | https://docs.grok.com/build/features/subagents | quote=match |
| C8 | OK | primary | https://docs.grok.com/build/features/subagents | quote=match; number(quote)=match; number(quote)=match |
| C9 | OK | primary | https://docs.grok.com/build/features/sandbox | quote=match |
| C10 | CHECK BY HAND | primary | https://docs.grok.com/grok-bot/skills-routines-and-automations | no quote or number to check; a person must read the source |
| C11 | NOT FOUND (declared) |  |  | price not stated on the pages that were read |

## What this does not check
- Whether the source itself is correct, or whether the claim interprets it correctly.
- Paraphrases. Only exact quotes (after fixed normalization) and numbers are matched.
- Numbers written as words ("ten") are not numbers to this tool.
- number(page) means the number was only looked for anywhere on the page, which is weaker than number(quote).

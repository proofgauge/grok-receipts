#!/bin/sh
# Re-fetch the public Grok docs pages used by the demo.
set -e
cd "$(dirname "$0")"
grok-receipts fetch --id S1 --url https://docs.grok.com/grok-bot/approvals-security-and-privacy --sources sources.json
grok-receipts fetch --id S2 --url https://docs.grok.com/grok-bot/skills-routines-and-automations --sources sources.json
grok-receipts fetch --id S3 --url https://docs.grok.com/build/features/subagents --sources sources.json
grok-receipts fetch --id S4 --url https://docs.grok.com/build/features/sandbox --sources sources.json
grok-receipts fetch --id S5 --url https://docs.grok.com/build/features/hooks --sources sources.json

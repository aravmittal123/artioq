# AI usage

## In the product

Artioq understands customers with rules that run on its own server. The pilot replay made no model request.

An optional NVIDIA-hosted model can suggest which question to ask when a reply is unclear. It is off by default and on for the hosted site, where a real answer was seen on 26 December. It receives only intent labels, or the names of the address parts still open, never the customer's words, name, phone, address or AWB. It cannot confirm, write to the courier or change a rule.

Outbound calling, also off, would use Sarvam for speech and dialogue. Sarvam would hear the call. Artioq still makes every decision, and by default a spoken yes goes to a person.

## In development

AI coding assistants, including Codex and Claude Code, helped write code, tests and documentation under the owner's direction. Commits made with Claude Code since 24 December 2026 carry a co-author line. Earlier commits do not record which assistant was used.

AI also reviewed the Hindi and Tamil wording. That is not a native-speaker review, which is [still pending](MULTILINGUAL_QUALITY.md).

## Checks on AI work

Behaviour is checked by automated tests against PostgreSQL, a replay of the client's 300 sample conversations and earlier disposable sandbox writes. Results and limits are in [the test report](PHASE_8_TEST_REPORT.md).

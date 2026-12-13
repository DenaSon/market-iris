# Security policy

MarketIris currently includes a signal engine with opt-in demo/tester execution; real accounts are blocked. Never commit broker credentials, account identifiers, API keys, Telegram bot tokens, personal data or production configuration. Use environment variables or a suitable secret manager for future backend credentials, and sanitized fixtures for testing.

Future control interfaces must authenticate and authorize commands, enforce account ownership, expire commands, prevent replays, and never allow external requests to bypass hard risk controls. Keep the ability to disable new entries without disabling protection of open positions.

Until a private reporting channel is configured, do not disclose exploitable vulnerabilities or sensitive details in public issues. Contact the repository maintainer privately when a suitable channel is available.

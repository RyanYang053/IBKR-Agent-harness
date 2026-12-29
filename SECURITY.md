# Security

Report a vulnerability privately with GitHub's **Report a vulnerability** button on the [Security tab](https://github.com/RyanYang053/IBKR-Agent-harness/security). If the button is missing, open an issue that only asks for a private contact, without details. Include the version, the impact and a reproduction with made-up data.

Please do not post credentials, account numbers or statements anywhere, and do not test with a live brokerage login.

Of particular interest:

- a private tool or database reachable from a `--public-only` server
- any path from outside text (filings, web pages, notes) to a write or an approval
- a way to approve a proposal without the user
- `fetch_public_url` reaching a private address
- account numbers or amounts in logs, telemetry or a tearsheet made with `--hide-amounts`

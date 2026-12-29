# Get your IBKR statement

The harness reads an **Activity Flex Query**: a report you define once in IBKR Client Portal and download as XML. It is read-only and needs no API access to your account. It takes about five minutes.

## 1. Create the query

1. Sign in to [Client Portal](https://www.interactivebrokers.com/portal) and open **Performance & Reports → Flex Queries**.
2. Next to **Activity Flex Query**, choose **+**.
3. Name it (for example `agent`) and add these sections. Inside each one, **Select All** fields is fine.

| Section | Options | Used for |
| --- | --- | --- |
| Account Information | | account type (TFSA, IRA, …) |
| Net Asset Value (NAV) in Base | | value and returns (**required**) |
| Open Positions | Summary | holdings, risk (**required**) |
| Trades | Execution | tax, attribution, habits |
| Cash Transactions | Detail; every type | deposits, dividends, withholding tax |
| Transfers | | shares moved in from another broker |
| Corporate Actions | | splits |
| Change in NAV | | cross-check of your deposits |

4. Under **Delivery Configuration** set:

| Setting | Value |
| --- | --- |
| Accounts | all the accounts you want to see together |
| Format | XML |
| Period | Last 365 Calendar Days |

5. Under **General Configuration** set:

| Setting | Value |
| --- | --- |
| Date Format | `yyyyMMdd` (or `yyyy-MM-dd`) |
| Time Format | `HHmmss` |
| Date/Time Separator | `;` (semicolon) |
| Breakout by Day | No |

6. Save, then **Run** it and keep the XML file.

IBKR changes the wording of these screens now and then; the section names are what matters.

## 2. Import it

```bash
ibkr-agent init --statement flex.xml
ibkr-agent doctor
```

`init` lists the accounts it found, guesses which are registered (TFSA, RRSP, FHSA, IRA) and writes a config you can edit. `doctor` tells you if a section is missing.

**Older history.** One query covers up to 365 days. For cost base and tax you want every trade, so run the query again for earlier years with a custom date range and import each file. Order does not matter, and importing a file twice changes nothing.

## 3. Optional: download it automatically

1. On the Flex Queries page, open **Flex Web Service Configuration**, switch it on and copy the token.
2. Note the query ID (the **i** icon next to your query).
3. Put both in your environment, never in a file inside the repository:

```bash
export IBKR_FLEX_TOKEN=...
export IBKR_FLEX_QUERY_ID=...
ibkr-agent sync-flex
```

The token can only fetch reports. It cannot trade or move money. It expires; `sync-flex` says so when it does.

## If something is off

| Message | What to do |
| --- | --- |
| `unsupported date` | Set the date format to `yyyyMMdd`. |
| `missing required 'NAV in Base'` | Add that section to the query. |
| `Open Positions must include the Summary level` | Tick **Summary** in Open Positions. |
| `unexpected account U…` | Add it under `finance.accounts` in the config. |
| Returns: *deposits do not match IBKR's totals* | Add Cash Transactions and Transfers to the query, then import again. |
| `date_mismatch` | One account ends on another day. Export all accounts in one query. |

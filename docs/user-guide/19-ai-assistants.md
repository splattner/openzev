# Connecting an AI Assistant

Ask an AI assistant about billing readiness, invoice changes or import
errors using the [Model Context Protocol](https://modelcontextprotocol.io)
(MCP). openZEV supports read-only queries from clients such as Claude Code,
Claude Desktop, Codex, Cursor and n8n. Tools respect your community permissions
and openZEV records tool calls in the audit log.

## Privacy note

Your assistant may send participant names, consumption, invoice amounts
and audit history to its model provider, possibly outside Switzerland.
Check where the provider processes data and whether your community accepts
that use before enabling MCP or sharing a key.

## Enabling it

An administrator must turn the feature on first — it is off by default:

1. Open **Platform → Settings → Functions**.
2. Enable `mcp_server_enabled`.

While the flag is off, the MCP endpoint does not exist as far as any caller
can tell (`404`, whether or not they are signed in).

## Creating a key for the assistant

1. Open **Account → Tokens & keys → New API key**.
2. Give the key a descriptive name, such as `claude-code-mcp`, and set an expiry.
3. Tick **Read-only key**. This allows all MCP tools while restricting what
   the key can do elsewhere in the API.
4. Choose **Create key** and copy the value. openZEV shows it only once.

Only admins and accounts that manage or view a community can use the MCP
endpoint. If the account has only the participant role, openZEV returns `403`.

## Connecting a client

The endpoint is `https://<your-openzev-host>/api/v1/mcp/`, speaking MCP's
*Streamable HTTP* transport. Send the key as a bearer token.

### Claude Code

```bash
claude mcp add --transport http openzev \
  https://your-openzev.example.com/api/v1/mcp/ \
  --header "Authorization: Bearer ozv_3f9a1c04b7e2_kR8vN2pQ..."
```

### Generic MCP client configuration

Most desktop clients (Claude Desktop via a local HTTP-to-stdio bridge, Cursor,
…) take a JSON block naming the server:

```json
{
  "mcpServers": {
    "openzev": {
      "url": "https://your-openzev.example.com/api/v1/mcp/",
      "headers": {
        "Authorization": "Bearer ozv_3f9a1c04b7e2_kR8vN2pQ..."
      }
    }
  }
}
```

### n8n

Add an **MCP Client** node. Under **Server Transport**, choose *Streamable HTTP*.
Set **MCP Endpoint URL** to `https://your-openzev.example.com/api/v1/mcp/`.
Under **Authentication**, choose header authentication and enter
`Authorization: Bearer ozv_3f9a1c04b7e2_kR8vN2pQ...`.

Labels may vary by n8n version.

## What you can ask

Ask a question in plain language. The assistant can use these tools.

| Tool | Answers |
| --- | --- |
| `list_zevs` | Which ZEVs can I see? (call this first to get a ZEV's id) |
| `list_participants` | Who is in this ZEV, since when, and which metering points are they assigned to? The tool returns names, dates, participant IDs, assignments, meter IDs and types, whether an account exists and onboarding status. It excludes email and postal addresses, phone numbers and IBANs. |
| `period_readiness` | Can this billing period be invoiced, and what is blocking it? |
| `find_invoices` | Which invoices match this participant / period / status? |
| `explain_invoice` | Break one invoice down into its line items, and compare it with the participant's previous invoice |
| `import_triage` | What happened in recent metering imports, and what went wrong? |
| `consumption_summary` | Consumption, production and self-consumption over a date range, by month, day or hour (hour for up to a week); for the whole ZEV it also shows each participant's consumption and how much of it came from the ZEV |
| `consumption_profile` | A participant's average day: how much they use in each hour, and how much of it comes from the ZEV's own solar |
| `data_gaps` | Which metering points are missing readings, and where? |
| `live_energy` | What the ZEV produces and uses right now, how much is spare, which metering points report, and when production is expected to peak (only when live energy data is switched on; indicative, never billing) |
| `audit_query` | Who did what, and when? |

Try asking “Is Q2 ready to bill for ZEV Sonnenhof?”, “Why did invoice
OZV-00013 increase from last quarter?” or “Which meters have gaps in the last
30 days?”

## Limits

- **Read-only.** The assistant cannot change records, approve or send invoices.
- **Aggregated consumption.** Tools group readings by month, day or hour.
  Hourly results cover up to one week. Raw 15-minute readings are unavailable.
- **API key required.** Clients must support an API key in the `Authorization`
  header (`Bearer` or `Api-Key`). OAuth-only clients cannot connect.
- **Limited result sets.** Invoice searches by name scan the 500 most recent invoices.
  Narrow the period or use the participant ID to find older invoices. Import
  checks scan the 250 most recent imports across the communities you can access. If the
  assistant reports partial counts, check the [import history](05-metering-import.md)
  even if it found no problems.

## Revoking access

Choose **Account → Tokens & keys → Revoke**. The assistant loses access on
its next request. [An admin can also revoke the key](16-api-keys.md#an-administrator-can-revoke-your-key).

## Audit trail

openZEV records the tool, arguments, key prefix and, when available, the
community. In the platform audit log, look for **AI assistant query** from
**AI assistant**. Admins can filter by `mcp.tool.call` under **Technical filters**.
You can also ask the assistant to check the log with `audit_query`.

## Troubleshooting

| Symptom | Cause |
| --- | --- |
| `404` on the endpoint | Ask an administrator to check `mcp_server_enabled`. |
| `401` | Missing, wrong, revoked or expired key. Same causes as any other API key — see [API Keys → Troubleshooting](16-api-keys.md#troubleshooting). |
| `403` | Your key's account manages or views no community (for example, it is only a participant), or its access was removed. Only admins, managers and viewers can use MCP. |
| The assistant says a tool failed with "Permission denied" or "not found" | Check the community or invoice ID and your access to that community. |
| Answers feel stale | Ask the assistant to call the tool again — MCP calls always read live data, there is no caching layer of its own. |

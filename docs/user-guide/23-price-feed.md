# Electricity prices for evcc and Home Assistant

openZEV supplies current and forecast electricity prices to external tools. Each token reads prices for **one community**. It cannot read meters or change settings.

For a [fixed producer share](07-tariff-configuration.md#fixed-producer-share),
`component=local` needs the grid price, the base feed-in price and any add-ons the
tariff includes. An unpublished quarter can leave the local forecast empty.

## Connect a device

1. Ask an administrator to enable **price_feed_enabled** under **Platform → Settings → Functions**. This lets members of **every enabled community** issue tokens.
2. Open **Account → Tokens & keys → New price feed token**. Name the connection, choose your community and an expiry, then choose **Create token**.
3. Copy the token while it is visible. Use a separate token per tool and keep it private. Send it over HTTPS in the `Authorization` header. Never put it in a URL or share a configuration containing it.
4. Replace the host and token placeholders below. Use the full token, including the `ozp_` prefix.

Choose **Revoke** on the same tab to disconnect a tool. An administrator can also revoke a token. The next request fails if the token expires, your access ends, or the administrator disables the community or feed. Replace a lost or exposed token and revoke the old one.

## evcc

Merge these [custom tariffs](https://docs.evcc.io/en/reference/configuration/tariffs) into your evcc configuration. Use the same evcc token for both tariffs. Omit `feedin` if you have no export tariff. **Keep the jq line** so evcc reads each `price` as `value`. A missing `value` can appear as zero.

```yaml
tariffs:
  currency: CHF
  grid:
    type: custom
    interval: 15m  # Refresh the forecast every 15 minutes
    forecast:
      source: http
      jq: 'map({start, end, value: .price}) | tostring'
      uri: "https://openzev.example.org/api/v1/price-feed/series/?component=grid&vat=incl&resolution=15m"
      headers:
        - Authorization: "Bearer ozp_REPLACE_ME"
  feedin:
    type: custom
    interval: 15m  # Refresh the forecast every 15 minutes
    forecast:
      source: http
      jq: 'map({start, end, value: .price}) | tostring'
      uri: "https://openzev.example.org/api/v1/price-feed/series/?component=feed_in&vat=incl&resolution=15m"
      headers:
        - Authorization: "Bearer ozp_REPLACE_ME"
```

The `resolution=15m` option requests only full quarters with one price. If the rate changes at 12:05, evcc receives no price for 12:00–12:15. Without this option, shorter intervals can prevent evcc from loading the forecast.

Run `evcc tariff` and compare a published interval with openZEV. Both values are in CHF per kWh. Check that the hours you need are present. evcc can load an empty or incomplete forecast without reporting an error. Leave additional taxes and charges off these tariffs to avoid counting them twice.

## Home Assistant

Set the Home Assistant currency to **CHF**. Save the header in `secrets.yaml`.

```yaml
openzev_price_header: "Bearer ozp_REPLACE_ME"
```

Add a [REST sensor](https://www.home-assistant.io/integrations/rest/) in `configuration.yaml`. If you already have a `rest` list, append this entry to it.

```yaml
rest:
  - resource: "https://openzev.example.org/api/v1/price-feed/current/?component=grid&vat=incl"
    headers:
      Authorization: !secret openzev_price_header
    scan_interval: 60
    sensor:
      - name: "openZEV grid price"
        unique_id: openzev_grid_price
        unit_of_measurement: "CHF/kWh"
        value_template: "{{ value_json.price | default(none) if value_json is defined else none }}"
```

1. Reload RESTful entities or restart Home Assistant. Check **Settings → Tools → States** (**Developer tools → States** in older versions) for a numeric `sensor.openzev_grid_price` with unit `CHF/kWh`.
2. In **Settings → Dashboards → Energy**, open **Electricity** and add or edit a grid connection. Select your existing kWh meter under **Energy imported from grid**.
3. Under **Cost tracking**, choose **Use an entity with current price** and select the new **openZEV grid price** sensor. Save.
4. For export, add a second REST entry with `component=feed_in`, a different name and a unique ID. Choose it for the grid export price.

When openZEV returns HTTP 404 for a missing price, the sensor shows `unknown` and Energy may report a non-numeric price until the next successful poll. Keep the one-minute polling interval to stay within the token budget.

A grid price applied to a meter that also records local energy can only estimate your costs. openZEV determines the actual split for billing.

## Prices and availability

- `component=grid` (default) is the import price, `local` is the community energy price and `feed_in` is the export rate. A negative export rate means exporting costs money.
- The total sums all applicable per-kWh tariffs, including time bands, percentages, fees and levies. Fixed fees and one-off charges are excluded. Rates are shared across the community.
- `vat=incl` (default) applies the community’s VAT rules for that Swiss date. `vat=excl` uses the entered prices before VAT adjustments. Invoice rounding and the VAT rate at the end of a billing period can make the final bill differ.
- `GET /api/v1/price-feed/current/` returns `price`, `unit`, `valid_from`, `valid_until`, `component` and `vat`. Append `?format=plain` for a bare number. An unavailable current price returns HTTP 404.
- `GET /api/v1/price-feed/series/` returns a flat array of `start`, `end` and numeric `price` slots. It starts at the current quarter hour and covers 48 hours by default. For one Swiss day use `?from=2026-10-25&to=2026-10-26`. The end is exclusive. Offset timestamps also work. Encode a plus sign as `%2B`. The limit is 168 elapsed hours. Split a seven-day request that includes the autumn clock change.
- Unpublished prices are omitted. A series with any gaps still returns HTTP 200 with `X-Price-Feed-Complete: false`, even for an empty array. An unpublished quarterly reference can also leave export prices unavailable. Avoid automations that replace an unknown price with zero.
- HTTP 401 means the credential or its access is no longer valid. HTTP 429 means the tool should poll less often. The default limit is 240 requests per hour per token across both endpoints.

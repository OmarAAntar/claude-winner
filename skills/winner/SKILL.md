---
name: winner
description: Decide if a product is a winning product before you spend on ads. Paste an AliExpress / Alibaba / Shopify link, answer a few numbers (country, landed cost, intended price, ad budget), and get a 0-100 score with a WINNER / TESTABLE / RISKY / PASS verdict — backed by real margin math, global competitor prices, and local availability. Use when the user says winning product, is this product worth it, product research, validate a product, should I sell this, or pastes a product URL and asks if it is good.
user-invokable: true
argument-hint: <product-url>
version: 1.0.0
category: ecommerce
---

# Winning-Product Validator

User-invokable: `/winner <product-url>`

Decide whether a product is worth testing **before** spending on ads. The verdict
rests on three legs: **unit economics** (deterministic math), **global price &
demand** (web research), and **local availability** (web research in the user's
country). Money math is a hard gate — a product with no margin cannot be a winner
no matter how trendy it is.

Default market is **Lebanon** (COD, WhatsApp, Instagram/Facebook sellers, OLX,
USD pricing) but every step is country-parametrized — use whatever country the
user gives.

All scripts live under the skill root; run them with `python3 scripts/<name>.py`.
`product_math.py` is stdlib-only. If `fetch_product.py` or `search_market.py`
report a missing module, run them with the skill's venv python instead:
`~/.claude/skills/claude-winner/.venv/bin/python scripts/<name>.py`.

---

## Step 1 — Gather inputs

Run `python3 scripts/fetch_product.py <url>` to auto-fill the product title,
image, and price where possible.

> AliExpress / Alibaba load prices via JavaScript and bot-block crawlers, so
> `needs_manual: true` is normal. Shopify own-store links usually extract cleanly
> via the `.json` endpoint. Never invent a price — if it wasn't extracted, ask.

Then collect the numbers below. Ask only for what wasn't extracted or provided.
Keep it to one tight batch of questions, not a long interrogation:

| Input | Required | Notes |
|---|---|---|
| Product link | yes | AliExpress / Alibaba / own store |
| Country you sell to | yes | default Lebanon if user is unsure |
| Product cost (per unit) | yes | what you pay the supplier |
| Shipping to your country (per unit) | yes | the "cost to bring it in" |
| Intended sell price | yes | your retail price |
| Total ad budget for the test | yes | the budget for this one product test |
| Payment-processor fee % | no | default 3% |
| Expected returns % | no | default 0 |
| Known CPC or conversion rate | no | improves the CPA estimate if known |

## Step 2 — Run the money math

```
python3 scripts/product_math.py \
  --product-cost <c> --shipping <s> --sell-price <p> --ad-budget <b> \
  --currency <CUR> [--txn-fee-pct <f>] [--returns-pct <r>]
```

Read back `economics` (contribution margin, margin %, markup, breakeven CPA/ROAS)
and `scores.margin_score`. Note any `flags` — if `NEGATIVE_MARGIN` appears, the
product already fails; still finish the research so the user understands why.

## Step 3 — Research global + local in parallel

Spawn **both** agents in a single message (parallel) via the Agent tool. Pass each
the product title/category, the country, the user's intended sell price, and the
breakeven CPA from Step 2.

- `agents/winner-global.md` → global price range, demand & validation, saturation,
  product attributes, **and an estimated CPA range (low/mid/high)** for this niche
  + country.
- `agents/winner-local.md` → local availability, local sellers & prices, local
  opportunity for the user's country.

Each agent returns a JSON block. They use `scripts/search_market.py` (and their
WebSearch/WebFetch tools) to find prices.

## Step 4 — Lock ad feasibility with a realistic CPA

Re-run the math with the global agent's CPA estimate so the projection and the
ad-feasibility score reflect reality:

```
python3 scripts/product_math.py ... --est-cpa <mid> --cpa-range <low> <mid> <high>
```

Take `scores.ad_feasibility_score`, the `projection`, the `sensitivity` table, and
the final `verdict_cap` from this run.

## Step 5 — Compute the Winner Score

Six weighted sub-scores, each 0–100:

| Category | Weight | Source |
|---|---|---|
| Profit Margin | 25% | `product_math` → `margin_score` |
| Ad Feasibility | 20% | `product_math` → `ad_feasibility_score` |
| Demand & Validation | 20% | `winner-global` |
| Saturation (inverse: less = better) | 15% | `winner-global` |
| Local Opportunity | 10% | `winner-local` |
| Product Attributes | 10% | `winner-global` |

`Winner Score = Σ (sub_score × weight)`. Weights sum to 100 (25+20+20+15+10+10).

## Step 6 — Apply the hard gate, then band

First honor `verdict_cap` from Step 4 (money overrides the rubric):

- `verdict_cap = "PASS"` (negative margin or no ad room) → verdict is **PASS**, whatever the score.
- `verdict_cap = "RISKY"` (thin margin) → verdict is capped at **RISKY**.
- otherwise → band the Winner Score:

| Score | Verdict |
|---|---|
| 75–100 | 🏆 **WINNER** |
| 60–74 | ⚠️ **TESTABLE** (test with discipline) |
| 40–59 | 🟧 **RISKY** |
| 0–39 | ❌ **PASS** |

## Step 7 — Output

Print the verdict block (below) to the user **and** write it to `WINNER-REPORT.md`
in the current directory.

```
🏆 WINNER SCORE: 78 / 100 — WINNER

Product: [title]
Source: [aliexpress] → selling in [Lebanon]

MONEY (per order, [CUR])
  Landed cost:          9.50
  Sell price:          29.99
  Contribution margin: 19.59   (65% margin, 3.2x markup)
  Breakeven CPA:       19.59   Breakeven ROAS: 1.5x
  Est. CPA ([country]): 8.00  → 2.4x headroom

PROJECTION (budget [CUR] 300 @ est. CPA 8.00)
  ~37 orders → ~1,124 revenue → ~435 net profit (ROAS 3.8x)

SCORECARD
  Profit Margin         95/100  ×25%
  Ad Feasibility        90/100  ×20%
  Demand & Validation   70/100  ×20%
  Saturation            55/100  ×15%
  Local Opportunity     80/100  ×10%
  Product Attributes    65/100  ×10%

GLOBAL PRICE: [low]–[high] (median ~[x]) across [n] sellers
LOCAL ([country]): [n] sellers, ~[low]–[high] / [availability read]

VERDICT: WINNER — [one line: the strongest reasons].
WATCH:   [one line: the biggest risk to manage].
NEXT:    [one line: concrete next move — e.g. price at X, cap CPA at Y, lead with Z angle].
```

Keep the report skimmable. The user wants a decision, not an essay.

## Error handling

| Scenario | Response |
|---|---|
| Product price not extractable | Ask the user; never fabricate cost/price |
| Country not given | Default to Lebanon; state the assumption |
| `NEGATIVE_MARGIN` flag | Verdict PASS; show exactly how much they lose per order |
| Search returns nothing for local market | Report "no local sellers found" as a *positive* opportunity signal, not an error |
| AliExpress/Alibaba fully blocked | Proceed on user-provided numbers + global search on the product name |

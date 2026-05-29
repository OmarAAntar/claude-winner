# Claude Winner — Project Instructions

## What This Is

Claude Winner is a Claude Code skill that decides whether a product is a
**winning product** worth testing — *before* the user spends on ads. The user
pastes a product link (AliExpress / Alibaba / own Shopify store) and gives a few
numbers; the skill returns a 0–100 Winner Score and a WINNER / TESTABLE / RISKY /
PASS verdict.

It is the sibling of `claude-ecom`: claude-ecom audits a store you already run,
claude-winner validates a product before you commit. Default market is **Lebanon**
but every step is country-parametrized.

## Repository Structure

```
claude-winner/
├── .claude-plugin/
│   └── plugin.json            # Plugin manifest
├── skills/
│   └── winner/SKILL.md        # The /winner orchestrator
├── agents/
│   ├── winner-global.md       # Global price + demand + saturation + CPA estimate
│   └── winner-local.md        # Local availability + pricing + opportunity
├── scripts/
│   ├── product_math.py        # Margin / breakeven / projection engine (stdlib only)
│   ├── fetch_product.py       # Best-effort product extractor from a link
│   └── search_market.py       # Keyless DuckDuckGo search helper
├── install.sh / install.ps1
├── requirements.txt
└── pyproject.toml
```

## Architecture

### Flow

```
/winner <url>
  → fetch_product.py <url>          # auto-fill title/price where possible
  → ask user for missing numbers    # country, cost, shipping, sell price, ad budget
  → product_math.py                 # margin, breakeven CPA/ROAS, margin_score
  → spawn winner-global + winner-local IN PARALLEL
        winner-global → price range, demand, saturation, attributes, CPA range
        winner-local  → local sellers, availability, local opportunity
  → product_math.py --est-cpa <mid> # lock ad_feasibility_score + projection
  → combine 6 sub-scores with weights → Winner Score
  → apply verdict_cap (hard gate) → band the verdict
  → print verdict block + write WINNER-REPORT.md
```

### Scoring Weights

| Category | Weight |
|---|---|
| Profit Margin | 25% |
| Ad Feasibility | 20% |
| Demand & Validation | 20% |
| Saturation (inverse) | 15% |
| Local Opportunity | 10% |
| Product Attributes | 10% |

Weights sum to 100. Profit Margin and Ad Feasibility come from `product_math.py`;
the rest from the two agents.

### Hard Gate

`product_math.py` emits `verdict_cap`. Money math overrides the rubric:

- **NEGATIVE_MARGIN** (lose money per order) or **NO_AD_ROOM** (CPA ≥ margin) → verdict **PASS**.
- **THIN_MARGIN** (margin < 15% or markup < 1.5x) → verdict capped at **RISKY**.

### Verdict Bands

- 75–100 → 🏆 WINNER
- 60–74 → ⚠️ TESTABLE
- 40–59 → 🟧 RISKY
- 0–39 → ❌ PASS

## Conventions

- All skills use kebab-case directories.
- SKILL.md stays under 500 lines / 5000 tokens.
- Agents are invoked via the Agent tool, never Bash.
- Python scripts: docstring + argparse CLI + JSON output.
- `product_math.py` is **stdlib-only** so it always runs; `fetch_product.py` and
  `search_market.py` need `requests` + `beautifulsoup4`. If `python3 scripts/...`
  reports a missing module, run the skill's venv python at
  `~/.claude/skills/claude-winner/.venv/bin/python` instead.
- Never fabricate a price or cost. If extraction fails, ask the user.
- Every estimate (especially CPA) is labelled as an estimate, not a promise.

## Output Files

- `WINNER-REPORT.md` — the verdict block + scorecard, written to the cwd.

## Install

```bash
bash install.sh   # macOS/Linux
.\install.ps1     # Windows
```

## Usage

```
/winner <product-url>
```

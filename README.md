# Claude Winner

> Winning-product validator for [Claude Code](https://claude.ai/code). **Paste a product link, answer a few numbers, and find out if it's worth testing — before you spend a dollar on ads.**

Sibling of [claude-ecom](https://github.com/OmarAAntar/claude-ecom). Where claude-ecom audits a store you already run, claude-winner validates a product *before* you commit to it.

---

## What It Does

Drop an **AliExpress / Alibaba / Shopify** link and tell it your numbers (country, landed cost, intended price, ad budget). You get back:

- A **Winner Score** (0–100) and a clear verdict: 🏆 **WINNER** · ⚠️ **TESTABLE** · 🟧 **RISKY** · ❌ **PASS**
- **Real unit economics** — contribution margin, markup, breakeven CPA & ROAS, and a profit projection for your budget
- **Global prices** — what sellers worldwide charge, plus demand and saturation reads
- **Local availability** — who already sells it in your country and at what price (default market: **Lebanon**)
- A one-screen report, not a 20-page essay

The math is a **hard gate**: a product with no margin or no room to advertise is a PASS no matter how trendy it looks.

## Sample Output

```
🏆 WINNER SCORE: 78 / 100 — WINNER

Product: Magnetic Car Phone Mount
Source: aliexpress → selling in Lebanon

MONEY (per order, USD)
  Landed cost:          9.50
  Sell price:          29.99
  Contribution margin: 19.59   (65% margin, 3.2x markup)
  Breakeven CPA:       19.59   Breakeven ROAS: 1.5x
  Est. CPA (Lebanon):   8.00  → 2.4x headroom

PROJECTION (budget USD 300 @ est. CPA 8.00)
  ~37 orders → ~1,124 revenue → ~435 net profit (ROAS 3.8x)

SCORECARD
  Profit Margin         95/100  ×25%
  Ad Feasibility        90/100  ×20%
  Demand & Validation   70/100  ×20%
  Saturation            55/100  ×15%
  Local Opportunity     80/100  ×10%
  Product Attributes    65/100  ×10%

GLOBAL PRICE: $19–$39 (median ~$27) across 8 sellers
LOCAL (Lebanon): 2 sellers, ~$35–45 / not widely available

VERDICT: WINNER — strong margin + ad headroom, validated demand, thin local competition.
WATCH:   moderate global saturation; win on offer and creative angle.
NEXT:    price at $29.99, cap test CPA at ~$12, lead with the "one-hand mount" hook.
```

## How It Works

Three legs feed one score:

1. **Unit economics** — `scripts/product_math.py` (pure Python, deterministic). Margin, breakeven CPA/ROAS, profit projection, and a sensitivity table across CPAs.
2. **Global research** — the `winner-global` agent finds worldwide prices, scores demand and saturation, and estimates a realistic CPA range for your country + niche.
3. **Local research** — the `winner-local` agent finds local sellers and prices and scores how much room a new seller has.

**Winner Score weights**

| Category | Weight | Source |
|---|---|---|
| Profit Margin | 25% | `product_math` |
| Ad Feasibility | 20% | `product_math` |
| Demand & Validation | 20% | `winner-global` |
| Saturation (less = better) | 15% | `winner-global` |
| Local Opportunity | 10% | `winner-local` |
| Product Attributes | 10% | `winner-global` |

Sum: 100. The two research agents run in parallel — they're the slowest leg.

**Verdict bands:** 75–100 WINNER · 60–74 TESTABLE · 40–59 RISKY · 0–39 PASS. Negative margin or no ad room forces a PASS regardless of score.

## Install

### macOS / Linux
```bash
git clone https://github.com/OmarAAntar/claude-winner.git
cd claude-winner
bash install.sh
```

### Windows
```powershell
git clone https://github.com/OmarAAntar/claude-winner.git
cd claude-winner
.\install.ps1
```

**Requirements:** Python 3.10+, Claude Code

## Usage

```
/winner <product-url>
```

Then answer the prompts:

| Input | Required |
|---|---|
| Country you sell to | yes (default Lebanon) |
| Product cost per unit (supplier) | yes |
| Shipping to your country per unit | yes |
| Intended sell price | yes |
| Total ad budget for the test | yes |
| Payment fee %, expected returns %, known CPC/CVR | optional |

You can also pass numbers up front, e.g. *"/winner <url> — Lebanon, cost $6.50, shipping $3, sell $29.99, budget $300"*, and it will only ask for what's missing.

## Market Focus

The default market is **Lebanon** (cash on delivery, WhatsApp, Instagram/Facebook shops, OLX, USD pricing) — but every step takes your country as input, so it works anywhere. The unit-economics math is universal.

## Disclaimer

The CPA and demand estimates are research-based starting points, not guarantees. Real costs are whatever your ad account says once you test. Treat the verdict as a go/no-go filter, not financial advice.

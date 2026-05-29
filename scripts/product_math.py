#!/usr/bin/env python3
"""
product_math.py — Deterministic margin / ad-feasibility engine for product validation.

Takes the numbers a dropshipper actually controls (supplier cost, shipping to
country, intended sell price, ad budget) and returns the unit economics plus two
financial sub-scores that feed the /winner rubric. No web access, no guessing —
just transparent arithmetic so the verdict can't be hand-waved.

Usage:
    python product_math.py \
        --product-cost 6.50 --shipping 3.00 \
        --sell-price 29.99 --ad-budget 300 \
        [--currency USD] [--txn-fee-pct 3.0] [--fulfillment 0] \
        [--returns-pct 0] [--target-markup 3.0] \
        [--est-cpa 8 | --cpc 0.60 --cvr 2.0] [--cpa-range 5 8 12]

Output: a single JSON object on stdout.

Notes on the model:
  * landed_cost   = product_cost + shipping + fulfillment (per unit)
  * txn_fee       = sell_price * txn_fee_pct / 100  (payment-processor cut)
  * gross_profit  = sell_price - landed_cost - txn_fee  (before ads)
  * returns_reserve = sell_price * returns_pct / 100  (optional, off by default)
  * contribution_margin = gross_profit - returns_reserve  (money available per order to spend on ads)
  * breakeven_cpa = contribution_margin  (most you can pay to acquire one order and still not lose money)
  * Returns are modelled as a flat reserve, not a full refund-plus-lost-goods chain — kept deliberately
    simple so the number is explainable rather than falsely precise.
"""

import argparse
import json
import sys


def _round(x, n=2):
    if x is None:
        return None
    return round(float(x), n)


def _lerp_score(value, points):
    """Piecewise-linear score from sorted (value, score) breakpoints.

    Clamps below the first point and above the last point.
    """
    if value <= points[0][0]:
        return float(points[0][1])
    if value >= points[-1][0]:
        return float(points[-1][1])
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= value <= x1:
            if x1 == x0:
                return float(y1)
            t = (value - x0) / (x1 - x0)
            return float(y0 + t * (y1 - y0))
    return float(points[-1][1])


# margin_pct -> score. ~65%+ margin is excellent for paid-traffic dropshipping;
# below ~15% there is no room to buy traffic profitably.
MARGIN_BREAKPOINTS = [
    (0.10, 0), (0.20, 15), (0.30, 35),
    (0.40, 55), (0.50, 75), (0.60, 90), (0.70, 100),
]

# contribution_margin / est_cpa -> score. 1.0 is breakeven; pros want >=2x headroom.
AD_HEADROOM_BREAKPOINTS = [
    (0.70, 0), (1.00, 20), (1.30, 40),
    (1.60, 60), (2.00, 78), (2.50, 92), (3.00, 100),
]


def margin_score(margin_pct):
    return round(_lerp_score(margin_pct, MARGIN_BREAKPOINTS), 1)


def ad_feasibility_score(contribution_margin, est_cpa):
    if est_cpa is None or est_cpa <= 0:
        return None
    if contribution_margin <= 0:
        return 0.0
    ratio = contribution_margin / est_cpa
    return round(_lerp_score(ratio, AD_HEADROOM_BREAKPOINTS), 1)


def resolve_cpa(est_cpa, cpc, cvr):
    """Resolve an estimated cost-per-acquisition from either a direct CPA
    or a CPC + conversion-rate pair. Returns (cpa, how) or (None, None)."""
    if est_cpa is not None:
        return float(est_cpa), "provided"
    if cpc is not None and cvr is not None and cvr > 0:
        return float(cpc) / (float(cvr) / 100.0), "derived from CPC/CVR"
    return None, None


def project(contribution_margin, sell_price, ad_budget, cpa):
    """Profit projection at a given CPA."""
    if cpa is None or cpa <= 0:
        return None
    orders = ad_budget / cpa
    profit_per_order_after_ads = contribution_margin - cpa
    return {
        "cpa": _round(cpa),
        "orders": _round(orders, 1),
        "revenue": _round(orders * sell_price),
        "ad_spend": _round(ad_budget),
        "net_profit": _round(orders * profit_per_order_after_ads),
        "roas": _round(sell_price / cpa) if cpa else None,
        "profit_per_order_after_ads": _round(profit_per_order_after_ads),
    }


def evaluate(args):
    landed_cost = args.product_cost + args.shipping + args.fulfillment
    txn_fee = args.sell_price * args.txn_fee_pct / 100.0
    gross_profit = args.sell_price - landed_cost - txn_fee
    returns_reserve = args.sell_price * args.returns_pct / 100.0
    contribution_margin = gross_profit - returns_reserve

    margin_pct = contribution_margin / args.sell_price if args.sell_price else 0.0
    markup_x = args.sell_price / landed_cost if landed_cost else 0.0
    breakeven_cpa = contribution_margin
    breakeven_roas = (args.sell_price / contribution_margin) if contribution_margin > 0 else None

    cpa, cpa_source = resolve_cpa(args.est_cpa, args.cpc, args.cvr)

    # Sensitivity table across a range of CPAs.
    if args.cpa_range:
        cpa_points = sorted(set(args.cpa_range))
    elif breakeven_cpa > 0:
        cpa_points = sorted({_round(breakeven_cpa * f, 2)
                             for f in (0.3, 0.5, 0.7, 0.9)})
        if cpa is not None:
            cpa_points = sorted(set(cpa_points + [_round(cpa, 2)]))
    else:
        cpa_points = []
    sensitivity = [project(contribution_margin, args.sell_price, args.ad_budget, c)
                   for c in cpa_points]

    primary_projection = project(contribution_margin, args.sell_price, args.ad_budget, cpa)

    m_score = margin_score(margin_pct)
    af_score = ad_feasibility_score(contribution_margin, cpa)

    # Hard-gate flags. Money math overrides everything else in the rubric.
    flags = []
    if contribution_margin <= 0:
        flags.append("NEGATIVE_MARGIN")
    elif margin_pct < 0.15 or markup_x < 1.5:
        flags.append("THIN_MARGIN")
    if cpa is not None:
        if cpa >= contribution_margin:
            flags.append("NO_AD_ROOM")
        elif contribution_margin / cpa < 1.5:
            flags.append("TIGHT_AD_ROOM")

    if "NEGATIVE_MARGIN" in flags or "NO_AD_ROOM" in flags:
        verdict_cap = "PASS"
    elif "THIN_MARGIN" in flags:
        verdict_cap = "RISKY"
    else:
        verdict_cap = None

    return {
        "currency": args.currency,
        "inputs": {
            "product_cost": _round(args.product_cost),
            "shipping": _round(args.shipping),
            "fulfillment": _round(args.fulfillment),
            "sell_price": _round(args.sell_price),
            "ad_budget": _round(args.ad_budget),
            "txn_fee_pct": _round(args.txn_fee_pct),
            "returns_pct": _round(args.returns_pct),
            "target_markup": _round(args.target_markup),
        },
        "economics": {
            "landed_cost": _round(landed_cost),
            "txn_fee": _round(txn_fee),
            "returns_reserve": _round(returns_reserve),
            "gross_profit": _round(gross_profit),
            "contribution_margin": _round(contribution_margin),
            "margin_pct": _round(margin_pct * 100, 1),
            "markup_x": _round(markup_x, 2),
            "breakeven_cpa": _round(breakeven_cpa),
            "breakeven_roas": _round(breakeven_roas),
        },
        "ads": {
            "est_cpa": _round(cpa),
            "est_cpa_source": cpa_source,
            "projection": primary_projection,
            "sensitivity": sensitivity,
        },
        "pricing": {
            "suggested_price_at_target_markup": _round(landed_cost * args.target_markup),
            "current_markup_x": _round(markup_x, 2),
        },
        "scores": {
            "margin_score": m_score,
            "ad_feasibility_score": af_score,
        },
        "flags": flags,
        "verdict_cap": verdict_cap,
        "summary": _summary(args.currency, contribution_margin, margin_pct,
                            markup_x, breakeven_cpa, cpa, flags),
    }


def _summary(cur, cm, margin_pct, markup_x, be_cpa, cpa, flags):
    parts = [
        f"Contribution margin {cur} {cm:.2f}/order "
        f"({margin_pct * 100:.0f}% margin, {markup_x:.1f}x markup).",
        f"Breakeven CPA {cur} {be_cpa:.2f}.",
    ]
    if cpa is not None:
        room = cm / cpa if cpa else 0
        parts.append(f"At est. CPA {cur} {cpa:.2f} that is {room:.1f}x headroom.")
    if "NEGATIVE_MARGIN" in flags:
        parts.append("You LOSE money on every order before ads — this fails on math alone.")
    elif "NO_AD_ROOM" in flags:
        parts.append("Estimated ad cost per order exceeds your margin — no room to advertise profitably.")
    elif "THIN_MARGIN" in flags:
        parts.append("Margin is thin; paid traffic will be hard to make profitable.")
    elif "TIGHT_AD_ROOM" in flags:
        parts.append("Ad headroom is tight (<1.5x) — viable but unforgiving.")
    return " ".join(parts)


def main():
    p = argparse.ArgumentParser(description="Product unit-economics and ad-feasibility engine")
    p.add_argument("--product-cost", type=float, required=True, help="Supplier cost per unit")
    p.add_argument("--shipping", type=float, default=0.0, help="Shipping to bring one unit to your country")
    p.add_argument("--fulfillment", type=float, default=0.0, help="Per-order fulfillment/packaging cost")
    p.add_argument("--sell-price", type=float, required=True, help="Your intended retail price")
    p.add_argument("--ad-budget", type=float, required=True, help="Total ad budget for the test")
    p.add_argument("--currency", default="USD", help="Currency label (default USD)")
    p.add_argument("--txn-fee-pct", type=float, default=3.0, help="Payment-processor fee %% (default 3)")
    p.add_argument("--returns-pct", type=float, default=0.0, help="Expected returns/refunds %% reserve (default 0)")
    p.add_argument("--target-markup", type=float, default=3.0, help="Markup multiple for the suggested price (default 3x)")
    p.add_argument("--est-cpa", type=float, default=None, help="Estimated cost per acquisition")
    p.add_argument("--cpc", type=float, default=None, help="Estimated cost per click (used with --cvr)")
    p.add_argument("--cvr", type=float, default=None, help="Estimated conversion rate %% (used with --cpc)")
    p.add_argument("--cpa-range", type=float, nargs="+", default=None, help="Explicit CPA points for the sensitivity table")
    args = p.parse_args()

    if args.sell_price <= 0:
        print(json.dumps({"error": "sell-price must be > 0"}))
        sys.exit(1)

    print(json.dumps(evaluate(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

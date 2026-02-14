def clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))

def score_dscr(dscr: float, lo=1.0, hi=1.5) -> float:
    if hi == lo:
        return 0.0
    return clamp((dscr - lo) / (hi - lo) * 100.0)

def score_ratio(r: float, lo: float, hi: float) -> float:
    if hi == lo:
        return 0.0
    return clamp((r - lo) / (hi - lo) * 100.0)

def score_runway(months: float, lo=3.0, hi=9.0) -> float:
    if hi == lo:
        return 0.0
    return clamp((months - lo) / (hi - lo) * 100.0)

def score_all(metrics: dict, manual_overrides: dict | None = None) -> dict:
    """
    Returns:
      category: loan(0-40), numeric(0-25), pm(0-20), pr(0-15)
      total: 0-100
    manual_overrides can include keys:
      numeric_1,numeric_2,numeric_3, pm_1,pm_2,pm_3, pr_1,pr_2,pr_3 (0-100)
    """
    manual_overrides = manual_overrides or {}

    # Loan (40): DSCR 15, equity 8, runway 7, conservative_black 10
    s_dscr = score_dscr(metrics["dscr"])
    s_eq = score_ratio(metrics["equity_ratio"], 0.10, 0.30)
    s_run = score_runway(metrics["runway_months"])
    s_black = 100.0 if metrics["conservative_black"] == 1 else 0.0

    loan = (s_dscr*15 + s_eq*8 + s_run*7 + s_black*10) / 100.0  # 0-40

    # Manual categories defaults to 0 unless filled
    n1 = float(manual_overrides.get("numeric_1", 0) or 0)
    n2 = float(manual_overrides.get("numeric_2", 0) or 0)
    n3 = float(manual_overrides.get("numeric_3", 0) or 0)
    numeric = (n1*8 + n2*8 + n3*9) / 100.0  # 0-25

    p1 = float(manual_overrides.get("pm_1", 0) or 0)
    p2 = float(manual_overrides.get("pm_2", 0) or 0)
    p3 = float(manual_overrides.get("pm_3", 0) or 0)
    pm = (p1*7 + p2*7 + p3*6) / 100.0  # 0-20

    r1 = float(manual_overrides.get("pr_1", 0) or 0)
    r2 = float(manual_overrides.get("pr_2", 0) or 0)
    r3 = float(manual_overrides.get("pr_3", 0) or 0)
    pr = (r1*5 + r2*5 + r3*5) / 100.0  # 0-15

    total = loan + numeric + pm + pr
    return {
        "items": {
            "loan_dscr": s_dscr,
            "loan_equity": s_eq,
            "loan_runway": s_run,
            "loan_black": s_black,
            "numeric_1": n1, "numeric_2": n2, "numeric_3": n3,
            "pm_1": p1, "pm_2": p2, "pm_3": p3,
            "pr_1": r1, "pr_2": r2, "pr_3": r3,
        },
        "category": {"loan": loan, "numeric": numeric, "pm": pm, "pr": pr},
        "total": total
    }

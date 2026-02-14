def compute_metrics_from_inputs(inp: dict) -> dict:
    sales_plan = float(inp.get("sales_plan", 0) or 0)
    factor = float(inp.get("sales_factor", 0.7) or 0.7)
    sales_cons = sales_plan * factor

    gross = float(inp.get("gross_margin", 0.5) or 0.5)
    fixed_m = float(inp.get("fixed_monthly", 0) or 0)
    var_rate = float(inp.get("var_rate", 0.2) or 0.2)

    da = float(inp.get("depreciation", 0) or 0)
    pbt = float(inp.get("pbt", 0) or 0)
    interest = float(inp.get("interest", 0) or 0)
    principal = float(inp.get("principal", 0) or 0)

    equity = float(inp.get("equity", 0) or 0)
    total_fund = float(inp.get("total_fund", 0) or 0)
    cash = float(inp.get("cash", 0) or 0)

    # Metrics
    denom = (principal + interest)
    dscr = (pbt + da + interest) / denom if denom != 0 else 0.0
    equity_ratio = (equity / total_fund) if total_fund != 0 else 0.0
    runway_months = (cash / fixed_m) if fixed_m != 0 else 0.0

    cons_gross_profit = sales_cons * gross
    cons_fixed_y = fixed_m * 12
    cons_var_y = sales_cons * var_rate
    cons_op = cons_gross_profit - cons_fixed_y - cons_var_y
    conservative_black = 1 if cons_op > 0 else 0

    return {
        "sales_plan": sales_plan,
        "sales_factor": factor,
        "sales_conservative": sales_cons,
        "dscr": dscr,
        "equity_ratio": equity_ratio,
        "runway_months": runway_months,
        "conservative_black": conservative_black,
        "cons_gross_profit": cons_gross_profit,
        "cons_fixed_y": cons_fixed_y,
        "cons_var_y": cons_var_y,
        "cons_op": cons_op,
    }

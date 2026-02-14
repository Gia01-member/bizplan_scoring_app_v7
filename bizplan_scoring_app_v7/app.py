import streamlit as st
import pandas as pd
from logic.metrics import compute_metrics_from_inputs
from logic.scoring import score_all
from logic.rubric import level_and_taxonomy
from report.pdf import build_pdf_report

st.set_page_config(page_title="融資通過｜事業計画スコアリング", layout="wide")

st.title("融資通過｜事業計画スコアリング")
st.caption("数値入力（Excel/手入力）→主要指標→採点→判定→改善ToDo→PDFまで。手動採点はチェックリストで半自動化できます。")

with st.sidebar:
    st.header("1) 入力方法")
    mode = st.radio("選択", ["Excelテンプレをアップロード", "画面で手入力（簡易）"])
    st.markdown("---")
    st.header("2) 手動採点の方法")
    manual_mode = st.radio("選択", ["チェックリスト（推奨）", "数値で直接入力（0-100）"])
    prefer_excel_checklist = st.checkbox("Excelのチェックリスト結果を優先（アップロード時）", value=False)
    st.markdown("---")
    make_pdf = st.checkbox("PDFレポートを生成する", value=True)

def render_inputs_form():
    st.subheader("手入力（簡易）")
    col1, col2, col3 = st.columns(3)
    with col1:
        sales = st.number_input("売上（計画）[年]", min_value=0.0, value=0.0, step=100000.0)
        factor = st.number_input("売上保守係数", min_value=0.0, max_value=1.0, value=0.7, step=0.05)
        gross = st.number_input("粗利率", min_value=0.0, max_value=1.0, value=0.5, step=0.05)
        var_rate = st.number_input("変動費率", min_value=0.0, max_value=1.0, value=0.2, step=0.05)
    with col2:
        fixed_m = st.number_input("固定費（月）[円]", min_value=0.0, value=0.0, step=50000.0)
        da = st.number_input("減価償却費[年]", min_value=0.0, value=0.0, step=10000.0)
        pbt = st.number_input("税引前利益[年]", value=0.0, step=10000.0)
        interest = st.number_input("支払利息[年]", min_value=0.0, value=0.0, step=1000.0)
    with col3:
        principal = st.number_input("借入元金返済額[年]", min_value=0.0, value=0.0, step=10000.0)
        equity = st.number_input("自己資金[円]", min_value=0.0, value=0.0, step=100000.0)
        total_fund = st.number_input("総調達額[円]", min_value=0.0, value=0.0, step=100000.0)
        cash = st.number_input("手元資金[円]", min_value=0.0, value=0.0, step=100000.0)

    return {
        "sales_plan": sales,
        "sales_factor": factor,
        "gross_margin": gross,
        "fixed_monthly": fixed_m,
        "var_rate": var_rate,
        "depreciation": da,
        "pbt": pbt,
        "interest": interest,
        "principal": principal,
        "equity": equity,
        "total_fund": total_fund,
        "cash": cash,
    }

def read_inputs_from_excel(file) -> dict:
    import openpyxl
    wb = openpyxl.load_workbook(file, data_only=True)
    ws = wb["Sheet_A_入力"]
    labels = {row[0].value: row[1].value for row in ws.iter_rows(min_row=3, max_row=15, min_col=1, max_col=2)}
    return {
        "sales_plan": float(labels.get("売上（計画）[年]", 0) or 0),
        "sales_factor": float(labels.get("売上保守係数（例：0.7）", 0.7) or 0.7),
        "gross_margin": float(labels.get("粗利率（例：0.5）", 0.5) or 0.5),
        "fixed_monthly": float(labels.get("固定費（月）[円]", 0) or 0),
        "var_rate": float(labels.get("変動費率（売上比）", 0.2) or 0.2),
        "depreciation": float(labels.get("減価償却費[年]", 0) or 0),
        "pbt": float(labels.get("税引前利益[年]", 0) or 0),
        "interest": float(labels.get("支払利息[年]", 0) or 0),
        "principal": float(labels.get("借入元金返済額[年]", 0) or 0),
        "equity": float(labels.get("自己資金[円]", 0) or 0),
        "total_fund": float(labels.get("総調達額（自己資金＋借入＋補助金等）[円]", 0) or 0),
        "cash": float(labels.get("手元資金（現金同等物）[円]", 0) or 0),
    }


def read_checklist_scores_from_excel(file) -> dict:
    """Compute manual scores from raw checklist rows in Sheet_B_チェック.
    Robust to column shifts (v2〜v5) and does NOT require Excel to have calculated formulas.
    """
    import openpyxl
    wb = openpyxl.load_workbook(file, data_only=True)
    if "Sheet_B_チェック" not in wb.sheetnames:
        return {}
    ws = wb["Sheet_B_チェック"]

    # Header row is 3 in our templates
    header_row = 3
    headers = {}
    for c in range(1, 30):
        v = ws.cell(header_row, c).value
        if v:
            headers[str(v).strip()] = c

    col_yes = headers.get("Yes/No(0/1)", 3)
    col_weight = headers.get("重み", 4)

    # Tag column: in templates it's the last column before evidence fields, named "備考"
    col_tag = headers.get("備考")
    if not col_tag:
        col_tag = headers.get("タグ")
    if not col_tag:
        # fallback: historically it was column F
        col_tag = 6

    target_tags = {
        "numeric_1": "P/L整合",
        "numeric_2": "投資回収",
        "numeric_3": "資金繰り",
        "pm_1": "人的実行力",
        "pm_2": "固定費管理",
        "pm_3": "KPI管理",
        "pr_1": "顧客具体性",
        "pr_2": "チャネル確度",
        "pr_3": "実績・証拠",
    }
    counts = {k: 0.0 for k in target_tags}
    maxn = {k: 3.0 for k in target_tags}

    for r in range(4, ws.max_row + 1):
        cat = ws.cell(r, 1).value
        if isinstance(cat, str) and cat.startswith("自動生成スコア"):
            break

        tag = ws.cell(r, col_tag).value
        if not tag:
            continue
        tag = str(tag).strip()

        yn = ws.cell(r, col_yes).value
        w = ws.cell(r, col_weight).value
        try:
            yn = int(yn)
        except Exception:
            yn = 0
        try:
            w = float(w)
        except Exception:
            w = 1.0

        if yn != 1:
            continue

        for key, t in target_tags.items():
            if tag == t:
                counts[key] += 1.0 * w

    out = {}
    for key in target_tags:
        out[key] = round((counts[key] / maxn[key]) * 100.0, 0) if maxn[key] else 0.0
    return out

    ws = wb["Sheet_B_チェック"]
    # Find the summary table header "キー" row
    key_row = None
    for r in range(1, ws.max_row+1):
        if ws.cell(r,1).value == "キー":
            key_row = r
            break
    if not key_row:
        return {}
    overrides = {}
    for r in range(key_row+1, key_row+1+9):
        key = ws.cell(r,1).value
        score = ws.cell(r,4).value
        if key and score is not None:
            # key like "numeric_1（P/L整合）"
            k = str(key).split("（")[0]
            overrides[k] = float(score)
    # Map to scoring keys
    return {
        "numeric_1": overrides.get("numeric_1", 0),
        "numeric_2": overrides.get("numeric_2", 0),
        "numeric_3": overrides.get("numeric_3", 0),
        "pm_1": overrides.get("pm_1", 0),
        "pm_2": overrides.get("pm_2", 0),
        "pm_3": overrides.get("pm_3", 0),
        "pr_1": overrides.get("pr_1", 0),
        "pr_2": overrides.get("pr_2", 0),
        "pr_3": overrides.get("pr_3", 0),
    }




def read_evidences_from_excel(file) -> list[dict]:
    """Read evidence type/url/memo from Sheet_B_チェック. Only Yes=1 rows are included."""
    import openpyxl
    wb = openpyxl.load_workbook(file, data_only=True)
    if "Sheet_B_チェック" not in wb.sheetnames:
        return []
    ws = wb["Sheet_B_チェック"]
    evidences = []
    for r in range(4, ws.max_row+1):
        cat = ws.cell(r,1).value
        if isinstance(cat,str) and cat.startswith("自動生成スコア"):
            break
        if cat is None:
            continue
        yn = ws.cell(r,3).value
        etype = ws.cell(r,7).value  # G
        url = ws.cell(r,8).value    # H
        memo = ws.cell(r,9).value   # I
        if yn == 1 and (etype or url or memo):
            evidences.append({
                "category": str(cat or ""),
                "item": str(ws.cell(r,2).value or ""),
                "type": str(etype or "未分類"),
                "url": str(url or ""),
                "memo": str(memo or ""),
            })
    return evidences

def checklist_ui() -> dict:
    st.subheader("チェックリスト（Yes/No）→手動採点を自動生成")
    st.caption("各ブロック3項目。Yesが多いほどスコアが上がります。必要なら後で数値で上書きも可能。")
    blocks = [
        ("numeric_1", "数値整合｜P/L整合", [
            "売上→粗利→費用→利益が1枚で整合（根拠あり）",
            "保守売上（×0.7等）でもP/Lが崩れない説明がある",
            "固定費と変動費の定義が明確（内訳・見積根拠）",
        ]),
        ("numeric_2", "数値整合｜投資回収", [
            "投資内訳と投資効果（売上/削減）が結び付いている",
            "回収期間（Payback）が算出され妥当性を説明できる",
            "最悪ケースでも回収/延伸の説明がある",
        ]),
        ("numeric_3", "数値整合｜資金繰り", [
            "月次資金繰り表（入金/支払/返済/残高）がある",
            "入金サイト/支払サイト/在庫回転が反映されている",
            "返済（元金/利息）が月次CFに落ちている",
        ]),
        ("pm_1", "PM｜人的実行力", [
            "役割分担（経営者/スタッフ/外注）が明確",
            "採用/外注の時期が月次計画に入っている",
            "不足スキルの補完策（提携/外注/研修）が明記",
        ]),
        ("pm_2", "PM｜固定費管理", [
            "固定費の段階投入（最小固定費→拡張）が設計されている",
            "見直し余地（代替案）がある",
            "キャッシュ優先順位（支払順・守る費目）が明確",
        ]),
        ("pm_3", "PM｜KPI管理", [
            "KPIツリー（リード→商談→受注→継続）がある",
            "測定方法と頻度（週次/月次）が明記",
            "数値が落ちた時の改善アクションが定義されている",
        ]),
        ("pr_1", "PR｜顧客具体性", [
            "顧客像（誰が/どの場面で/何に困り/なぜ払う）が1枚で説明",
            "ターゲット規模が第三者データで示されている",
            "競合比較（価格/提供範囲/差別化）が表である",
        ]),
        ("pr_2", "PR｜チャネル確度", [
            "獲得チャネルが特定（紹介/広告/提携/イベント等）",
            "チャネル別のCPA/成約率/LTV仮説がある（概算可）",
            "販売プロセス（見積→契約→納品→請求→回収）が明確",
        ]),
        ("pr_3", "PR｜実績・証拠", [
            "テスト販売/予約/LOI/紹介状/既存取引などの証拠がある",
            "顧客の声/ケース（Before→After）がある",
            "提示価格の根拠（相場/競合/原価/価値）が説明できる",
        ]),
    ]
    overrides = {}
    for key, title, items in blocks:
        with st.expander(title, expanded=False):
            yes = 0
            for it in items:
                if st.checkbox(it, key=f"{key}:{it}"):
                    yes += 1
            overrides[key] = round(yes/len(items)*100, 0)
            st.write(f"→ 自動スコア：{overrides[key]:.0f} / 100")
    return overrides

def manual_number_ui() -> dict:
    st.subheader("手動採点（0〜100で直接入力）")
    cols = st.columns(3)
    fields = [
        ("numeric_1","数値整合｜P/L整合"),("numeric_2","数値整合｜投資回収"),("numeric_3","数値整合｜資金繰り"),
        ("pm_1","PM｜人的実行力"),("pm_2","PM｜固定費管理"),("pm_3","PM｜KPI管理"),
        ("pr_1","PR｜顧客具体性"),("pr_2","PR｜チャネル確度"),("pr_3","PR｜実績・証拠"),
    ]
    overrides={}
    for i,(k,label) in enumerate(fields):
        with cols[i%3]:
            overrides[k]=st.slider(label,0,100,0,1)
    return overrides

def improvement_todos(scores: dict, metrics: dict) -> list[str]:
    cat_scores = {
        "融資評価": scores["category"]["loan"],
        "数値整合": scores["category"]["numeric"],
        "PM": scores["category"]["pm"],
        "PR": scores["category"]["pr"],
    }
    weakest = min(cat_scores, key=cat_scores.get)
    todos = []
    if weakest == "融資評価":
        if metrics["dscr"] < 1.2:
            todos.append("DSCRを1.2以上に：固定費削減・粗利改善・返済条件見直し（返済期間延長等）")
        if metrics["equity_ratio"] < 0.2:
            todos.append("自己資金比率を20%へ：自己資金追加・投資額圧縮・補助金/助成金の併用")
        if metrics["runway_months"] < 6:
            todos.append("固定費耐久6ヶ月へ：初期固定費の変動費化・段階投入")
        if metrics["conservative_black"] == 0:
            todos.append("保守売上でも黒字へ：原価/外注の再設計＋価格根拠の補強")
    elif weakest == "数値整合":
        todos += [
            "P/Lの整合（売上→粗利→費用→利益）を1枚で説明可能にする",
            "投資回収（回収期間/ROI）と資金繰り（月次）を整合させる",
            "返済計画（元金・利息）を月次CFに落として“返せる”を証明",
        ]
    elif weakest == "PM":
        todos += [
            "体制（役割・採用時期・外注範囲）を月次計画に反映",
            "KPIを週次/日次に分解し管理方法を明記",
            "運用フロー（見積→受注→納品→請求→回収）を標準化",
        ]
    else:
        todos += [
            "顧客を具体化（誰が/何に困り/なぜ払う）を1枚で提示",
            "獲得チャネルの確度を証明（数値/提携/紹介元）",
            "証拠を増やす（テスト販売、予約、LOI、紹介状）",
        ]
    return todos[:3]

inputs = None
excel_overrides = {}
evidences = []

if mode == "Excelテンプレをアップロード":
    st.subheader("Excelテンプレをアップロード")
    up = st.file_uploader("テンプレ（v5推奨 / v4も可）で入力し、アップロードしてください", type=["xlsx"])
    if up:
        inputs = read_inputs_from_excel(up)
        excel_overrides = read_checklist_scores_from_excel(up)
        evidences = read_evidences_from_excel(up)
else:
    inputs = render_inputs_form()

manual_overrides = {}
if manual_mode == "チェックリスト（推奨）":
    manual_overrides = checklist_ui()
else:
    manual_overrides = manual_number_ui()



# Excelのチェックリスト由来スコアの扱い：
# - 「Excelのチェックリスト結果を優先」をONにした場合のみ、Excel側を優先します。
# - それ以外は、アプリ側（チェックリストUI/手動入力）を優先します。
if mode == "Excelテンプレをアップロード" and prefer_excel_checklist:
    for k, v in excel_overrides.items():
        # Excel側が0の場合は上書きしない（未計算/未記入の可能性があるため）
        if v is not None and float(v) > 0:
            manual_overrides[k] = float(v)
if inputs:
    metrics = compute_metrics_from_inputs(inputs)
    scores = score_all(metrics, manual_overrides=manual_overrides)
    level, taxonomy = level_and_taxonomy(scores["total"], attendance=1.0)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("総合点", f'{scores["total"]:.1f} / 100')
    c2.metric("評価", level)
    c3.metric("タキソノミー", taxonomy)
    c4.metric("DSCR", f'{metrics["dscr"]:.2f}')

    st.markdown("---")
    st.subheader("カテゴリ別スコア")
    df_cat = pd.DataFrame([scores["category"]]).rename(columns={
        "loan":"融資評価(40)",
        "numeric":"数値整合(25)",
        "pm":"PM(20)",
        "pr":"PR(15)"
    })
    st.dataframe(df_cat, use_container_width=True)

    st.subheader("主要指標")
    df_met = pd.DataFrame([{
        "DSCR": metrics["dscr"],
        "自己資金比率": metrics["equity_ratio"],
        "固定費耐久(月)": metrics["runway_months"],
        "保守黒字(0/1)": metrics["conservative_black"],
    }])
    st.dataframe(df_met, use_container_width=True)

    st.subheader("改善ToDo（優先3つ）")
    todos = improvement_todos(scores, metrics)
    for t in todos:
        st.write("•", t)

    if make_pdf:
        pdf_bytes = build_pdf_report(inputs, metrics, scores, level, taxonomy, todos, evidences=evidences)
        st.download_button("PDFレポートをダウンロード", data=pdf_bytes, file_name="融資通過_スコアリングレポート.pdf", mime="application/pdf")
else:
    st.info("左の入力方法を選び、数値を入力またはExcelをアップロードしてください。")

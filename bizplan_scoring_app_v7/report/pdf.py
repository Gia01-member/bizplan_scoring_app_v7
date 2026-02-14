from io import BytesIO
from collections import defaultdict
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont

# Japanese-capable built-in CID font (no external font files needed)
_JP_FONT_NAME = "HeiseiKakuGo-W5"

def _ensure_japanese_font():
    try:
        pdfmetrics.getFont(_JP_FONT_NAME)
    except Exception:
        pdfmetrics.registerFont(UnicodeCIDFont(_JP_FONT_NAME))

def build_pdf_report(inputs: dict, metrics: dict, scores: dict, level: str, taxonomy: str, todos: list[str], evidences: list[dict] | None = None) -> bytes:
    _ensure_japanese_font()

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4

    def set_font(size: int, bold: bool = False):
        # CID fonts don't have bold variants in the same way; we keep one font and vary size.
        c.setFont(_JP_FONT_NAME, size)

    y = h - 20*mm
    set_font(14)
    c.drawString(20*mm, y, "融資通過｜事業計画スコアリング レポート")
    y -= 10*mm

    set_font(10)
    c.drawString(20*mm, y, f"総合点：{scores['total']:.1f} / 100　評価：{level}　タキソノミー：{taxonomy}")
    y -= 8*mm

    set_font(11)
    c.drawString(20*mm, y, "主要指標")
    y -= 6*mm

    set_font(10)
    lines = [
        f"DSCR：{metrics['dscr']:.2f}",
        f"自己資金比率：{metrics['equity_ratio']:.1%}",
        f"固定費耐久（月）：{metrics['runway_months']:.1f}",
        f"保守売上でも黒字（0/1）：{metrics['conservative_black']}",
    ]
    for ln in lines:
        c.drawString(22*mm, y, f"・{ln}")
        y -= 5*mm

    y -= 3*mm
    set_font(11)
    c.drawString(20*mm, y, "カテゴリ別スコア（配点）")
    y -= 6*mm

    set_font(10)
    cat = scores["category"]
    lines = [
        f"融資評価（40）：{cat['loan']:.1f}",
        f"数値整合（25）：{cat['numeric']:.1f}",
        f"PM（20）：{cat['pm']:.1f}",
        f"PR（15）：{cat['pr']:.1f}",
    ]
    for ln in lines:
        c.drawString(22*mm, y, f"・{ln}")
        y -= 5*mm

    y -= 3*mm
    set_font(11)
    c.drawString(20*mm, y, "改善ToDo（優先3つ）")
    y -= 6*mm

    set_font(10)
    for t in todos:
        for wrap in wrap_text(t, 80):
            c.drawString(22*mm, y, f"・{wrap}")
            y -= 5*mm

    evidences = evidences or []
    if evidences:
        grouped = defaultdict(list)
        for ev in evidences:
            et = ev.get("type") or "未分類"
            grouped[et].append(ev)

        if y < 55*mm:
            c.showPage()
            y = h - 20*mm

        set_font(11)
        y -= 4*mm
        c.drawString(20*mm, y, "証拠一覧（種別ごと）")
        y -= 6*mm

        for et in sorted(grouped.keys()):
            if y < 25*mm:
                c.showPage()
                y = h - 20*mm

            set_font(10)
            c.drawString(20*mm, y, f"【{et}】")
            y -= 5*mm

            set_font(9)
            for ev in grouped[et][:25]:
                head = f"{ev.get('category','')}｜{ev.get('item','')}"
                for wrap in wrap_text(head, 88):
                    c.drawString(22*mm, y, f"・{wrap}")
                    y -= 4.5*mm
                url = ev.get("url","")
                memo = ev.get("memo","")
                if url:
                    for wrap in wrap_text(f"  - {url}", 88):
                        c.drawString(24*mm, y, wrap)
                        y -= 4.5*mm
                if memo:
                    for wrap in wrap_text(f"  - {memo}", 88):
                        c.drawString(24*mm, y, wrap)
                        y -= 4.5*mm
                y -= 1.5*mm
                if y < 20*mm:
                    c.showPage()
                    y = h - 20*mm
                    set_font(9)
            y -= 2*mm

    c.showPage()
    c.save()
    return buf.getvalue()

def wrap_text(text: str, width: int):
    out, buf = [], ""
    for ch in str(text):
        buf += ch
        if len(buf) >= width:
            out.append(buf)
            buf = ""
    if buf:
        out.append(buf)
    return out

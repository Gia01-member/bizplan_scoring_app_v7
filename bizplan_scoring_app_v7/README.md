# 融資通過｜事業計画スコアリング

## 1) セットアップ
```bash
pip install -r requirements.txt
```

## 2) 起動
```bash
streamlit run app.py
```

## 3) 使い方
- assets/ のExcelテンプレに入力→アプリにアップロード
- または画面で簡易入力
- 指標・スコア・判定を確認し、PDFレポートをDL


## v6 修正
- PM/PRが反映されない問題を修正：Excelの“計算済み値”に依存せず、チェックリスト行から直接スコア算出します。

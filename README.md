# symbol-or-substance

企業年報裡的 AI 揭露，從科技業擴散到非科技業時，擴散出去的是具體、可查證的內容，還是空泛的說法？

Information Management 課程小組專題（2026 秋季），已於 2026 年 12 月結束。完整內容見[報告](docs/report.pdf)與[簡報](docs/slides.pdf)。

## 結論

2,585 家美國大型上市公司、FY2022–FY2025 共 9,337 份年報、49,086 個 AI 段落。公司依產業分三圈：0 圈是 AI 技術供給產業，1 圈是高數位密集度產業，2 圈是低數位密集度產業。

| 假說 | 結果 |
|---|---|
| H1 兩種揭露都從 0 圈先出現 | 支持。實質揭露的領先有很大一部分來自軟體業 |
| H2 外圈的實質占比較低 | 部分支持。各圈拿掉最大的產業後差距消失 |
| H3 較晚開始談 AI 的公司，實質占比較低 | 支持，但差距大小隨年份調整的方式而變 |
| H4 同業先前的揭露和首次象徵揭露的關聯較強 | 不支持。兩種揭露都和同業有關聯，象徵沒有比較強 |

傳到外圈的多半是象徵揭露：2 圈「只有象徵、沒有實質」的年報從 6.0% 升到 44.0%。這些都是關聯，描述的是公司怎麼說，不是公司實際用了多少 AI。

## 報告的數字從哪裡來

各表各圖對應的檔案，以及重跑後和報告的比對，見 [`results/README.md`](results/README.md)。

## 重現

1. 裝 [uv](https://docs.astral.sh/uv/)，執行 `uv sync`。
2. 從 GitHub release `final-report` 下載 `data.tar.gz`，在 repo 根目錄解壓縮成 `data/`。
3. 執行分析，結果寫到 `data/analysis/`：

```sh
uv run python -m symsub.panel
uv run python analysis/h1_diffusion.py
uv run python analysis/h2_composition.py
uv run python analysis/h3_cohorts.py
uv run python analysis/h4_peers.py
```

要從抓年報、LLM 分類開始重做，見 [`docs/pipeline.md`](docs/pipeline.md)。那需要 `.env` 裡的 SEC 聯絡人與模型 API key，重跑分類的標籤也不會逐字相同。

## 結構

```
DECISIONS.md   範圍與做法的決定和理由
AGENTS.md      協作規範
codebook/      人工與 LLM 共用的 codebook
docs/          報告、簡報、提案；corpus.md 切段規則與字典，llm-pilot.md 模型試作，pipeline.md 操作指令
src/symsub/    管線程式，uv run python -m symsub.<模組>
  cohort       樣本名單、分圈
  corpus       抓 EDGAR 年報、切章節、抽 AI 段落
  issuer_rules、prepare_pilot、pilot_batch、classify   遮蔽公司名稱、LLM 分類與檢查
  panel        組 firm-year panel
  firm_size    基準年報的總資產
analysis/      H1–H4，一個 script 出一組表和圖
results/       報告所依據的彙總結果
tests/         uv run pytest
```

## 已知限制

- 標籤是三個語言模型的多數決。人工複核只有 15 段，不足以估計準確度。
- 沒有做外部驗證（AI 專利、H-1B、實質段落的可查證性稽核）。
- 標籤從 FY2022 開始，更早的揭露只知道有沒有提到 AI。
- 121 個超過 20,000 字元的段落沒有送進模型，也沒有逐一檢查。

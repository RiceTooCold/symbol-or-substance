# symbol-or-substance

企業年報裡的 AI 揭露，從科技業擴散到非科技業時，擴散出去的是具體、可查證的內容，還是空泛的說法？

## 研究設計

- **樣本**：2022 年為 large accelerated filer 的美國上市公司（約 2,600 家，含外國公司），名單固定在 2022 年，之後退出的公司保留。
- **期間**：FY2022–FY2025 的 10-K、20-F、40-F；2019–2021 只用來確認是不是首次揭露。
- **分圈**：依產業分三圈。0 圈是 AI 生產者（半導體、軟體、雲端），1 圈是 OECD 高數位密集度產業，2 圈是低數位密集度產業。
- **量測**：抽出 AI 段落，LLM 依 codebook 分類，人工雙編碼驗證。段落提到公司自己 AI 的具體系統、產品、流程、數字、負責單位或政策，算實質；只提 AI、沒有可查證的細節，算象徵。
- **分析**：
  - H1 兩種揭露是否都從 0 圈先出現；
  - H2 外圈的實質占比是否較低；
  - H3 晚加入的梯次是否較低；
  - RQ2（探索性）首次揭露是否跟著同業走。
- **外部驗證**：AI 專利、H-1B 的 AI 職缺、人工查證實質段落是否真的查得到。

完整設計見 `docs/proposal.pdf`；之後改過的範圍與做法以 `DECISIONS.md` 為準。

## 工作三塊

| 塊 | 內容 |
|---|---|
| 資料與分析 | 樣本名單、年報語料、外部資料、firm-year panel、各假說的分析 |
| 量測 | codebook、人工雙編碼、LLM 分類、信度、可查證性稽核 |
| 論述 | 方法附錄、報告、簡報 |

待辦與會議結論在 GitHub 釘選的 roadmap issue。

## 開始

1. 讀 `DECISIONS.md`，再讀 `docs/proposal.pdf` 的研究設計。
2. 協作規範在 `AGENTS.md`，人和 agent 共用。
3. 裝 [uv](https://docs.astral.sh/uv/)，執行 `uv sync`；把 `.env.example` 複製成 `.env`，填入 SEC 要求的聯絡人（`SEC_USER_AGENT`）。
4. 資料與產出放 [Google Drive](https://drive.google.com/drive/folders/1X3_TGIc_i3phE2ofFtxdmMS0ne9VOaQ9)，不進 git；本地放 `data/`，結構和 Drive 一致。

## 結構

```
DECISIONS.md   已定的範圍與做法
AGENTS.md      協作規範
docs/          提案；corpus.md 是章節對照、切段規則與 AI 字典
src/symsub/    管線程式，uv run python -m symsub.<模組>
  cohort       樣本名單、分圈
  corpus       抓 EDGAR 年報、切章節、抽 AI 段落
  sec          共用的 SEC 下載工具（User-Agent、限速、重試）
  external     PPUBS 專利、H-1B、SEC XBRL
  classify     LLM 分類與結果檢查（信度、稽核抽樣）
  panel        組 firm-year panel
analysis/      H1–H3、RQ2 的分析與圖，一個 script 出一組表或圖
codebook/      codebook 與編碼指引；人工編碼的樣本與結果是資料，放 Drive
report/        期末報告
tests/         uv run pytest
```

- 資料夾由第一個需要的 PR 建立，並更新這一節；上面列的還不一定存在。
- `symsub` 每塊先是一個 `.py` 檔，長到一個檔放不下再拆成資料夾。
- notebook 可以在本地用來探索，但不進 `main`；結果要留就改寫成 `analysis/` 的 script。
- 塊和塊之間靠 `data/` 裡的檔案銜接：讀上一塊的產出、寫自己的產出，這樣某一塊可以單獨重跑。

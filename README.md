# symbol-or-substance

企業年報裡的 AI 揭露，從科技業擴散到非科技業時，擴散出去的是具體、可查證的內容，還是空泛的說法？

## 研究設計

- **樣本**：2022 年為 large accelerated filer 的美國上市公司（約 2,600 家，含外國公司），名單固定在 2022 年，之後退出的公司保留。
- **期間**：FY2022–FY2025 的 10-K、20-F、40-F；2019–2021 只用來確認是不是首次揭露。
- **分圈**：依產業分三圈。0 圈是 AI 生產者（半導體、軟體、雲端），1 圈是 OECD 高數位密集度產業，2 圈是低數位密集度產業。
- **量測**：抽出 AI 段落，LLM 依 codebook 分類，人工雙編碼驗證。段落提到公司自己 AI 的具體系統、產品、流程、數字、負責單位或政策，算實質；只提 AI、沒有可查證的細節，算象徵。
- **分析**：
  - RQ1 跨產業擴散：兩種揭露怎麼從 0 圈擴散到外圈。
    - H1 兩種揭露是否都從 0 圈先出現；
    - H2 外圈的實質占比是否較低。
  - RQ2 公司怎麼加入 AI 揭露：加入時點和同業先前的揭露，和揭露是象徵或實質有什麼關聯。
    - H3（加入時點）晚加入的梯次，實質占比是否較低；
    - H4（同業先前的揭露）首次象徵揭露與同業先前揭露的關聯，是否比首次實質揭露強。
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
analysis/      H1–H4 的分析與圖，一個 script 出一組表或圖
codebook/      codebook 與編碼指引；人工編碼的樣本與結果是資料，放 Drive
report/        期末報告
tests/         uv run pytest
```

- 資料夾由第一個需要的 PR 建立，並更新這一節；上面列的還不一定存在。
- `symsub` 每塊先是一個 `.py` 檔，長到一個檔放不下再拆成資料夾。
- notebook 可以在本地用來探索，但不進 `main`；結果要留就改寫成 `analysis/` 的 script。
- 塊和塊之間靠 `data/` 裡的檔案銜接：讀上一塊的產出、寫自己的產出，這樣某一塊可以單獨重跑。

## 段落分類試作（#10）

資料組的段落表提供 `text`（目標）及 `prev_text`、`next_text`（前後文）。每次請求使用一個目標段落、同一版英文 codebook、章節和前後文。模型回傳的引文必須位於目標段落。產出保留逐段標籤、原文引文與位置、模型版本、重試紀錄，以及各公司年度的象徵與實質段落數。

```sh
PILOT=data/classification/pilot/12-firm-fy2022-25
uv run python -m symsub.prepare_pilot "$PILOT/issuer_rules.json" "$PILOT/canonical-input" \
  --firms data/corpus/pilot_firms.csv
uv run python -m symsub.classify "$PILOT/canonical-input/passages.csv" "$PILOT/gemma-canonical" \
  --ollama --model gemma4:12b --workers 1 --codebook codebook/codebook.md
uv run python -m symsub.pilot_results "$PILOT/canonical-input" "$PILOT/gemma-canonical" \
  "$PILOT/gemma-canonical-results" --firms data/corpus/pilot_firms.csv
```

同一批次中斷可使用原指令續跑。模型、輸入及 codebook 的指紋會在續跑前比對。使用 `--previous-inputs` 與 `--previous-run` 時，程式另比對每筆實際送出的文字、前後文和章節。保留舊批次的原始回覆目錄可追查沿用的標註。兩份完整結果可執行 `uv run python -m symsub.compare_pilots 第一份結果目錄 第二份結果目錄 比較目錄`，輸出逐段對照、分歧和 Cohen’s κ。

### 錨點清單格式與指定段落

現行 codebook 要模型對六種錨點各給一段 TARGET 原文引文或 `null`（`anchors` 物件），`anchor_types` 與 `substance` 由程式推出，不由模型判斷。這是預設的 `--label-schema checklist`。引文比對時壓縮空白，並把彎引號（’ ‘ ” “）與直引號視為同一字元。重現 504 段試作這類舊批次時，改用當時的 codebook 並加 `--label-schema legacy`。

`--ids` 只跑檔案列出的段落 ID（每行一個），其餘段落不送出；ID 清單的指紋寫進 `configuration.json`，續跑時一併比對。例如 validation B 組用 Nemotron 開推理：

```sh
PILOT=data/classification/pilot
uv run python -m symsub.pilot_batch "$PILOT/12-firm-fy2022-25/input/passages.csv" "$PILOT/validation/group-B/nemotron" \
  --ids "$PILOT/validation/group-B-ids.txt" --codebook codebook/codebook.md \
  --model nvidia/nemotron-3.5-super-vl:free --gateway-profile reasoning-stream --authenticated --workers 3
```

`.env` 放自己的 `KILO_API_KEY`。其他相容 chat completions 的服務用 `--provider meta`（讀 `META_API_KEY`，例如 `--model muse-ember-1.1`）或 `--provider openai`（讀 `OPENAI_API_KEY`）；每次請求的 `run.json` 記下 provider 與 endpoint。Kilo 免費模型每小時約 200 次請求，同一個 IP 上的所有免費模型共用；推理版 Nemotron 平均每段約 1.35 次請求，被截斷時會自動放寬輸出上限重試。中斷後用同一指令續跑。

### 輸入與評估

- 輸入預設沿用資料組的段落邊界。已完成的 504 段試作曾接回 Snap FY2024 的 `0001564408-25-000019-00408`；重現該批輸入時加 `--reproduce-page-repairs` 並保留原批次的 `preparation.json`。更動段落表後應重新比對文字、引文與上下文。
- 試作以各公司審過的正規表示式遮蔽申報公司，保留作為錨點的產品或交易對象名稱。部分名稱、縮寫與上下文仍可能讓讀者推知公司身分。擴充到全體樣本前須檢查簡稱、子公司和帶有公司名的產品怎麼處理。
- 這 504 段用於試作及描述模型間分歧，其中 169 段曾用於修訂 codebook。建立人工評估集時，優先從非試作公司分層抽樣。如須從試作公司抽樣，先取得 codebook 組的校準段落 ID 並排除。兩人各自盲標，計算信度後裁決，以裁決結果衡量各模型準確度。
- `passage_labels.csv` 的 `accepted_attempt`、`retry_count` 記錄原始標註用了幾次請求，包括沿用舊標註的段落。`retry_changed_messages`、`retry_changed_schema` 記錄最後一次與第一次送出的提示詞或輸出格式是否改變。精確設定與逐次錯誤見各批次的 `request.json`、`run.json` 和 `error.json`。失敗或尚未取得的段落保留待處理狀態。
- 試作包含 Kilo 的免費 Nemotron（要求關閉推理、使用 JSON 物件）與本機 Ollama 的 Gemma 4 12B、Granite 4.2 8B（關閉推理、seed 42、JSON schema）。Flint 的預覽樣本使用串流推理，未填入其他模型的結果。Gateway 可選 `--gateway-profile no-reasoning` 或 `reasoning-stream`，有帳號時以 `--authenticated` 讀取 `KILO_API_KEY`。研究全量的模型、供應商與成本估計待組內定案。

## 全量段落分類

全體樣本沿用試作流程：切段、遮蔽申報公司、逐段分類。遮蔽規則由 `symsub.issuer_rules` 依公司名稱、SEC 舊名與股票代號自動產生，試作 12 家沿用審過的規則。自動規則未逐家審查，會漏掉三個字母以下的簡稱、子公司與帶公司名的產品名。目標段落超過 20,000 字元的是切段失敗，先排除。

```sh
FULL=data/classification/full
uv run python -m symsub.corpus passages --workers 8 --out-dir "$FULL/corpus"
uv run python -m symsub.issuer_rules "$FULL/issuer_rules.json" \
  --keep data/classification/pilot/12-firm-fy2022-25/issuer_rules.json --corpus-passages "$FULL/corpus/passages.csv"
uv run python -c "import json,csv,sys; w=csv.writer(sys.stdout); w.writerow(['cik']); [w.writerow([k]) for k in json.load(open('$FULL/issuer_rules.json'))]" > "$FULL/firms.csv"
uv run python -m symsub.prepare_pilot "$FULL/issuer_rules.json" "$FULL/input" --corpus "$FULL/corpus" --firms "$FULL/firms.csv"
uv run python -c "import csv; from symsub.classify import load_passages; print('\n'.join(r['passage_id'] for r in load_passages(__import__('pathlib').Path('$FULL/input/passages.csv')) if len(r['target']) <= 20000))" > "$FULL/ids-max20k.txt"
uv run python -m symsub.pilot_batch "$FULL/input/passages.csv" "$FULL/muse-v7" --ids "$FULL/ids-max20k.txt" \
  --provider meta --model muse-ember-1.1 --codebook codebook/codebook.md --gateway-profile reasoning-stream \
  --workers 48 --max-requests-per-minute 125
```

Luna 用同一指令，改成 `--provider openai --model gpt-6-luna`，限速依自己帳號的上限調整。全量結果放 Drive 的 `data/classification/full/<模型>/`；切段結果在 `full/corpus/`，不蓋掉 `data/corpus/` 的試作版。Luna 有 13 段引文沒通過驗證，`labels-forced.csv` 仍收下最後一次的標籤並標出原因（見 `DECISIONS.md`）。

Meta 的 Muse 上限是每分鐘 150 次請求；`--max-requests-per-minute` 讓請求平均送出，避免瞬間超量被要求等 60 秒。斷網時所有 worker 暫停後重試；中斷後用同一指令續跑。

### 地端模型（llama.cpp）

Ollama 抓不了分片的 GGUF，也不能讓匯入的模型推理，所以 Qwen4 改用 llama.cpp 的 `llama-server`。`--num-ctx` 要等於伺服器每個 slot 的 context（`-c` 除以 `-np`），超過的段落會記為輸入錯誤、留待處理，不會讓整批停下。之後可用較大的 context、較少的 slot 補跑同一個輸出資料夾。

```sh
llama-server -m <第一個分片>.gguf --jinja -ngl 99 -c 294912 -np 12 --port 8080
uv run python -m symsub.pilot_batch "$FULL/input/passages.csv" "$FULL/qwen4-think-v7" --ids "$FULL/ids-max20k.txt" \
  --ollama --local-backend llamacpp --model qwen4-35b-a3b-ud-iq4_xs --think true --num-ctx 24576 --num-predict 16384 \
  --codebook codebook/codebook.md --workers 12
```

RTX 5090（32 GB）上 12 個 slot、每個 24k context 約用 29.6 GB，再多就會溢出到系統記憶體。

補跑時只有 `--num-ctx`、`--num-predict`、`--local-url` 可以跟原本不同，每次請求的輸出上限記在該次的 `request.json`，`run.json` 記最後一次執行的設定。Qwen4 全量有 15 段超過 24k，用 2 個 slot、每個 64k 補跑；1 段推理 10 次都用完 16,384 的輸出上限，再用 1 個 slot 補跑：

```sh
llama-server -m <第一個分片>.gguf --jinja -ngl 99 -c 65536 -np 1 --port 8080
uv run python -m symsub.pilot_batch "$FULL/input/passages.csv" "$FULL/qwen4-think-v7" --ids "$FULL/ids-max20k.txt" \
  --ollama --local-backend llamacpp --model qwen4-35b-a3b-ud-iq4_xs --think true --num-ctx 65536 --num-predict 32768 \
  --codebook codebook/codebook.md --workers 1
```

推理會多花時間，但不推理的地端模型 κ 只有 0.57–0.68（見 `DECISIONS.md`）。

## firm-year panel

讀全量三個模型的標籤（`data/classification/full/` 下的 `luna-v7`、`muse-v7`、`qwen4-think-v7`）、全量的 `passage_filings.csv` 和 `data/cohort/cohort.csv`，寫出 `data/panel/`：

```sh
uv run python -m symsub.panel                  # 三模型多數決（預設）
uv run python -m symsub.panel --labels luna    # 只用單一模型，做穩健性比較
```

- `passage_labels.csv`：逐段的章節、三個模型的主標籤與內容類型，以及實際採用的標籤與內容類型。
- `firm_year.csv`：FY2022–FY2025 每份年報一列，各標籤段數、`n_no_majority`（三個模型都不同）、`n_excluded`（超過 20,000 字元沒送模型）、實質占比 `q`（實質 ÷ 實質加象徵，沒有 AI 主張時留空）與把 AI 提及算成象徵的 `q_mention_as_symbolic`。
- `firm_year_breakdown.csv`：同樣的段數與 `q`，依章節（全部段落）和內容類型（只算實質與象徵）拆開；長表格式，`breakdown` 是 `section` 或 `content_type`，`value` 是章節或內容類型名稱，只列出至少有一段的組合，沒有那一列代表 0。
- `firms.csv`：名單上每家公司一列，圈別與首次出現的 FY。`first_keyword_fy` 用 FY2019–FY2025 的關鍵字命中；`first_claim_fy`、`first_symbolic_fy`、`first_substantive_fy` 只看 FY2022–FY2025 的標籤，FY2022 以前就已揭露的公司會顯示 2022。

標籤來源的決定見 `DECISIONS.md`。換來源會覆寫 `data/panel/`，各版要保留請另外存。

## 假說分析

讀 `data/panel/`，一個 script 出一組表或圖，寫到 `data/analysis/<假說>/`。換標籤來源時先重建 panel 再重跑；輸出的 `label_source` 欄記下用的是哪一版。

```sh
uv run python analysis/h1_diffusion.py    # H1：各圈首次揭露的累積比例
uv run python analysis/h2_composition.py  # H2：各圈的實質占比 Q
uv run python analysis/h3_cohorts.py      # H3：早晚梯次在相同追蹤距離的 Q
```

- H1 的分母是名單上該圈的全部公司（含之後退出的）。標籤只有 FY2022–FY2025，FY2022 是基期盛行率，FY2023 起才算新出現；關鍵字曲線（FY2019 起）只作參考。信賴區間是在各圈內重抽公司 1,000 次的 95% 百分位區間。新出現率（當年有交年報、還沒揭露過的公司中，當年首次出現的比例）也附信賴區間與圈間差距，用來區分「起跑點高」和「跑得快」。穩健性版本：只看年報全是 10-K 的公司（`10k_only`）、只用風險因子章節以外的段落判斷首次出現（`no_risk_factors`）、各圈排除最大的 SIC 2 位數產業（`drop_top_sic2`）、主要活動有爭議的代碼換到另一圈、改用單一模型的標籤。補充：每年有象徵、沒有實質的公司比例，以及象徵和實質哪個先出現。
- H2 的 Q 只算有 AI 主張的年報，各圈各年取公司-年等權平均，不把整圈段落合起來算；信賴區間在各圈內重抽公司（連同其各年）。穩健性版本：AI 提及算成象徵、各圈排除最大的 SIC 2 位數產業、主要活動有爭議的代碼換到另一圈、只看 10-K 的公司、拿掉風險因子章節、只看至少 3 個主張的年報、改用單一模型的標籤。所有年份合起來的結果有兩種：全部公司-年一起平均（`all`），以及四年各自平均後再等權平均（`all_year_balanced`），後者不受各圈揭露集中在哪幾年影響。另附同一內容類型內的比較（補充，不是新假說）。
- H3 的梯次照 DECISIONS：早期是關鍵字首次出現在 FY2020、FY2021，晚期是 FY2023，比較兩梯在第 e+2 年年報的 Q；進場前一年要有年報。追蹤年的年報缺漏、沒有命中、沒有 AI 主張的，分開列家數（`follow_up_status.csv`）。晚期 2 圈比較多，所以另報依晚期圈別組成加權的差距。穩健性版本：第 e+1 年、第 e+1 年只有象徵的公司（`symbolic_only`）、AI 提及算成象徵、含進場年不明的公司、各圈排除最大的 SIC 2 位數產業、只看 10-K、兩梯都取 FY2025（分開期間效果）、扣掉參照組（FY2019 就提 AI 的公司）同年的平均 Q、只用風險類以外的 AI 主張、改用單一模型的標籤。補充：首次實質揭露的時間（Kaplan–Meier）、同一內容類型內的比較。

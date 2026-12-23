# LLM 分類試作（#10）

2026-12-10。逐段標註，codebook 為定版（第四版加上 PR #13 審查的修改：假設、條件、可能、否定的用法算 AI 提及，類別改名為 `ai_claim`／`ai_mention`，claim test 的寫法；`codebook/codebook.md`，sha256 `cd749e16…cb473f322`）。三個模型都用定版重跑了調整集與驗證集。逐筆結果在 GitHub release `final-report` 的 `data/classification/pilot/codebook-v7/`，這裡只記方法與一致性。

## 設計：4 家調整、4 家驗證

原計畫是 12 家試作一起跑。實際做法改成兩階段，避免拿修規則用的段落評估規則：

1. **調整**：SS&C、Northern Trust、BorgWarner、Choice Hotels，共 84 段。用來修 codebook（第二到第四版）和挑模型。
2. **驗證**：從其餘 8 家依圈別分層抽 4 家，codebook 與模型都不再改。排除 Wipro（201 段，會主導結果）、Snap（FY2024 曾用來修 codebook）、Workhorse（沒有 AI 段落）後：
   - 0 圈 CrowdStrike、1 圈 Mizuho：各圈只剩一家，直接納入
   - 2 圈從 Suncor、SFL、National Fuel Gas 抽 2 家：`random.Random(20261210).sample(...)` → Suncor、SFL
   - 共 153 段；為了分工，依公司分層把段落平分給兩人執行，κ 一律合併計算

CrowdStrike 占 153 段的 80%，驗證結果主要反映軟體業。

## 模型

| 模型 | id | 設定 |
|---|---|---|
| GPT-6 Luna | `gpt-6-luna`（OpenAI API） | temperature 用預設值 1（模型不接受其他值） |
| NVIDIA Nemotron 3.5 Super VL | `nvidia/nemotron-3.5-super-vl:free`（Kilo） | 推理開（`--gateway-profile reasoning-stream`） |
| Meta Muse Ember 1.1 | `muse-ember-1.1`（Meta Model API） | 模型強制推理 |

三家不同公司，不拿同家族模型配對。不開推理或小模型時一致性不夠：84 段上，第四版配 Nemotron（不推理）、Gemma 4 12B、Muse 的主標籤 Fleiss κ 0.67；換成上表三個模型後 0.81。三個模型在調整集、驗證集都沒有失敗或無效的段落。

## 一致性

主標籤為四類（AI 主張實質／AI 主張象徵／AI 提及／非 AI）。substance、content_type、status 的 Fleiss κ 只算三個模型都判 `ai_claim` 的段落；兩兩 κ 只算該兩個模型都判 `ai_claim` 的段落，所以 n 不同。括號內為一致比例與 n。

驗證的 4 家有 55 段在 12/6 修 codebook（第一版到 PR #9 合併版）時用過：Mizuho、Suncor、SFL 的全部段落，以及 CrowdStrike 25 段。這 55 段的 κ 會偏高，所以並列排除後的 98 段（全是 CrowdStrike）。之後的人工評估集也要排除這 55 段。

**摘要（Fleiss κ）**

| 欄位 | 調整集（84） | 驗證集（153） | 驗證集排除 55 段（98） |
|---|---|---|---|
| 主標籤 | 0.81 | **0.82** | **0.77** |
| category | 0.87 | 0.90 | 0.86 |
| substance | 0.72（n=39） | 0.77（n=98） | 0.72（n=67） |
| content_type | 0.95（n=39） | 0.92（n=98） | 0.82（n=67） |
| status | 0.87（n=39） | 0.66（n=98） | 1.00（n=67） |

主標籤有任一模型不同的段落：調整集 15 段、驗證集 27 段（排除後 22 段）。

**兩兩 κ：Luna–Muse／Luna–Nemotron／Muse–Nemotron**

| 欄位 | 調整集 | 驗證集（153） | 驗證集排除 55 段（98） |
|---|---|---|---|
| 主標籤 | 0.77／0.88／0.77 | 0.83／0.78／0.85 | 0.78／0.71／0.83 |
| category | 0.83／0.95／0.83 | 0.85／0.88／0.97 | 0.80／0.80／1.00 |
| substance | 0.71／0.79／0.71 | 0.86／0.72／0.75 | 0.82／0.67／0.70 |
| content_type | 0.96／0.93／0.96 | 0.93／0.94／0.90 | 0.83／0.86／0.77 |
| status | 1.00／0.85／0.79 | 0.80／0.49／0.66 | 1.00／1.00／1.00 |

**沒達到 κ ≥ 0.8 的欄位**：排除 55 段後的主標籤（0.77）與 substance（調整集 0.72、排除後 0.72）。第四版時排除後的主標籤是 0.81、substance 0.77，定版重跑後都小幅下降。κ 是必要條件、不是充分條件，codebook 不再為拉高 κ 修改，這個落差列為已知限制，最終以模型對人工裁決標籤的準確度為準。

status 九成以上是 `in_use`，一致比例在 97% 以上，但 κ 對一兩段差異很敏感：驗證集 Luna–Nemotron 一致 98%，κ 卻只有 0.49；排除 55 段後三個模型 status 完全相同，κ 為 1.00。報告時一致比例與 κ 並列。

這是模型之間的一致性，不是準確度；人工雙編碼仍照 Roadmap 進行。

## 已知限制：剩下的分歧

以下兩類是第四版結果歸納的；定版重跑後抽看分歧段落，仍以這兩類為主：

- **產品或功能名算不算 `named_system`**（第四版 14 段 substantive／symbolic 分歧，多屬此類）：例如 Falcon Agent、Falcon for IT、「smart filtering」。三個模型對哪些名稱算具名 AI 系統判法不同，Nemotron 最常算成錨點。
- **AI 主張還是 AI 提及**（第四版 7 段）：產品段裡把 AI 寫成產業趨勢（如 Falcon 平台「為 AI 時代打造」），或 AI 跟公司服務的關係寫得很鬆，Luna 判 AI 提及、另兩個判 AI 主張。調整集裡則是供應商、資安事件為主體的風險段。

兩類都是 codebook 沒寫清楚的邊界。codebook 已定版、不再修改，這兩類列為已知限制：報告 substance 時應說明，產品名與鬆散歸屬的段落在模型間最不穩定。

## 方法細節

- **引文驗證**：錨點引文與 `evidence` 都必須是 `TARGET` 的原文片段（壓縮空白後比對），不合格就帶錯誤訊息重試。Nemotron 常把原文的彎引號 ’ 打成直引號 '，驗證集有 3 段重試 10～20 次都過不了；比對改成彎直引號視為同字後，1～2 次通過。其餘段落用舊版比對，修正只放行原本被擋的輸出。
- **截斷重試**：Nemotron 推理常用完 7,000 tokens 的輸出上限，重試時放寬到 24,576。定版重跑時 237 段共 321 次請求，每段多半 2～3 分鐘，偶有單次請求超過 10 分鐘逾時。Luna 237 段 248 次請求、Muse 260 次。
- **Muse 走 Kilo 或 Meta**：定版重跑全走 Meta Model API。第四版時曾在 84 段上兩邊各跑一次，主標籤 κ 0.87（7 段不同，都是上面兩類邊界段），推理模型本身有隨機性。Meta 每段約 8 秒，Kilo 40～55 秒。
- **額度**：Kilo 免費模型每小時約 200 次請求，同一 IP 共用。Meta Model API 的 Muse Ember 1.1 免費到 2026-12-15 23:59（太平洋時間），之後 input 每百萬 tokens 0.07 美元、output 0.35 美元；免費期每分鐘 150 次。

# LLM 分類試作（#10）

2026-12-09。逐段標註，codebook 為第四版（`codebook/codebook.md`，sha256 `35d12021…b31559bae`）。逐筆結果放 Drive 的 `data/classification/pilot/`，這裡只記方法與一致性。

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
| GPT-6 Luna | 待補 | |
| NVIDIA Nemotron 3.5 Super VL | `nvidia/nemotron-3.5-super-vl:free`（Kilo） | 推理開（`--gateway-profile reasoning-stream`） |
| Meta Muse Ember 1.1 | `meta/muse-ember-1.1:free`（Kilo）／`muse-ember-1.1`（Meta Model API） | 模型強制推理 |

三家不同公司，不拿同家族模型配對。不開推理或小模型時一致性不夠：84 段上，第四版配 Nemotron（不推理）、Gemma 4 12B、Muse 的主標籤 Fleiss κ 0.67；換成上表三個模型後 0.81。

## 一致性

主標籤為四類（自身實質／自身象徵／外部／非 AI）。substance、content_type、status 只算三個模型都判 own_ai 的段落。

**調整集（84 段）**

| 欄位 | n | Fleiss κ |
|---|---|---|
| 主標籤 | 84 | 0.81 |
| category | 84 | 0.87 |
| substance | 44 | 0.74 |
| content_type | 44 | 0.93 |
| status | 44 | 0.69 |

**驗證集**

驗證的 4 家有 55 段在 12/6 修 codebook（第一版到 PR #9 合併版）時用過：Mizuho、Suncor、SFL 的全部段落，以及 CrowdStrike 25 段。這 55 段的 κ 會偏高，所以兩個數字並列；排除後剩 98 段，全是 CrowdStrike。

| 欄位 | 153 段 Fleiss κ（n） | 排除 55 段後 Fleiss κ（n） | 排除後兩兩 κ：Luna–Muse／Luna–Nemotron／Muse–Nemotron |
|---|---|---|---|
| 主標籤 | **0.86**（153） | **0.81**（98） | 0.83／0.74／0.86 |
| category | 0.93（153） | 0.89（98） | 0.84／0.84／1.00 |
| substance | 0.81（102） | 0.77（69） | 0.85／0.68／0.77 |
| content_type | 0.91（102） | 0.85（69） | 0.78／0.78／1.00 |
| status | 0.64（102） | 0.75（69） | 0.66／0.66／1.00 |

153 段的兩兩 κ（主標籤）：Luna–Muse 0.88、Luna–Nemotron 0.80、Muse–Nemotron 0.89。之後的人工評估集也要排除這 55 段。

status 九成以上是 `in_use`，一致比例高但 κ 對一兩段差異很敏感。

這是模型之間的一致性，不是準確度；人工雙編碼仍照 Roadmap 進行。

## 已知限制：剩下的分歧

驗證集 21 段主標籤有任一模型不同（都是 CrowdStrike 或 Mizuho），原因集中在兩類，調整集的 15 段分歧也是這兩類：

- **產品或功能名算不算 `named_system`**（14 段 substantive／symbolic 分歧，多屬此類）：例如 Falcon Agent、Falcon for IT、「smart filtering」。三個模型對哪些名稱算具名 AI 系統判法不同，Nemotron 最常算成錨點。
- **自身還是外部**（7 段）：產品段裡把 AI 寫成產業趨勢（如 Falcon 平台「為 AI 時代打造」），或 AI 跟公司服務的關係寫得很鬆，Luna 判外部、另兩個判自身。調整集裡則是供應商、資安事件為主體的風險段。

兩類都是 codebook 沒寫清楚的邊界。codebook 以第四版定版、不再修改，這兩類列為已知限制：報告 substance 時應說明，產品名與鬆散歸屬的段落在模型間最不穩定。

## 方法細節

- **引文驗證**：錨點引文與 `evidence` 都必須是 `TARGET` 的原文片段（壓縮空白後比對），不合格就帶錯誤訊息重試。Nemotron 常把原文的彎引號 ’ 打成直引號 '，驗證集有 3 段重試 10～20 次都過不了；比對改成彎直引號視為同字後，1～2 次通過。其餘段落用舊版比對，修正只放行原本被擋的輸出。
- **截斷重試**：Nemotron 推理常用完 7,000 tokens 的輸出上限，重試時放寬到 24,576。每段平均約 1.35 次請求，中位數 88 秒。
- **Muse 走 Kilo 或 Meta**：驗證集的 Muse 有 127 段走 Kilo、26 段走 Meta Model API，`run.json` 的 `endpoint` 有記錄。84 段兩邊各跑一次，主標籤 κ 0.87（7 段不同，都是上面兩類邊界段），推理模型本身有隨機性。Meta 每段約 8 秒，Kilo 40～55 秒。
- **額度**：Kilo 免費模型每小時約 200 次請求，同一 IP 共用。Meta Model API 的 Muse Ember 1.1 免費到 2026-12-15 23:59（太平洋時間），之後 input 每百萬 tokens 0.07 美元、output 0.35 美元；免費期每分鐘 150 次。

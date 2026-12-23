# Cohen's kappa：Qwen4-35B-A3B（推論）vs Luna / Muse（全量 v7）

輸入：`qwen4-think-v7/labels.csv`（49,086 段）。主標籤：`ai_claim` 看 substance，其餘看 category；substance、content_type、status、anchor_types 只算兩邊都判 `ai_claim` 的段落。95% CI 為 bootstrap 1000 次。Luna 用 labels-forced.csv。

| 對照 | n | 主標籤 一致 | 主標籤 κ (95% CI) | category | substance | content_type | status | anchor_types |
|---|---|---|---|---|---|---|---|---|
| Luna vs Muse | 49,086 | 89.4% | 0.831 (0.827–0.835) | 0.872 | 0.803 | 0.872 | 0.716 | 0.745 |
| Qwen4 vs Luna | 49,086 | 89.1% | 0.829 (0.824–0.833) | 0.870 | 0.803 | 0.873 | 0.720 | 0.740 |
| Qwen4 vs Muse | 49,086 | 90.5% | 0.850 (0.846–0.854) | 0.886 | 0.831 | 0.910 | 0.783 | 0.785 |

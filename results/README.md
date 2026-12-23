# 報告的依據

報告（`docs/report.pdf`）的數字對應到這裡的檔案。這些是 2026-12-23 用 release `final-report` 的資料重跑 `analysis/` 得到的，欄位說明見各 script 開頭。

| 報告 | 檔案 |
|---|---|
| 4.1 各圈使用 AI 的比例（ABS） | `abs_validation/report.txt` 的 mean of candidate-mean rate by current ring |
| 6.1、Figure 2、Table 2 的 H1 與揭露落差 | `h1/` 的 `cumulative.csv`、`ring_gaps.csv`、`new_appearances.csv`、`symbolic_only.csv` |
| 6.2、Figure 3a、Table 2 的 H2 | `h2/` 的 `q_by_ring.csv`、`ring_gaps.csv`、`content_type.csv` |
| 6.3、Figure 3b、Table 2 的 H3 | `h3/` 的 `cohort_gaps.csv`、`q_by_cohort.csv`、`follow_up_status.csv`；段落總數在 `h2/paragraph_counts.csv` |
| 6.4、Figure 4、Table 2 的 H4 | `h4/` 的 `coefficients.csv`、`probability.csv` |
| Table 6 全量、6.5 的 κ | `agreement/kappa-luna-muse.md`、`agreement/kappa-qwen4.md` |
| 5.3.2、6.5 的人工複核 | `agreement/human_check.csv`（標註者以代號表示） |

報告的圖是另外排版的，和這裡的 PNG 數字相同、樣式不同。

## 和報告的比對

**H1–H3、ABS、人工複核**：核對過的數字全部一致，包括 Table 2 的估計值與信賴區間。

**H4**：報告用的程式沒有留在 repo，這裡是照報告 4.5 重寫的。結論相同，數字差在小數第二、三位。主模型的差異大小和「沒有美元總資產的公司怎麼處理」相當：這裡換算成美元，若改成只留有美元數字的公司，係數差就是 −0.076。

| 主模型 | 報告 | 重跑 |
|---|---|---|
| 象徵的 odds ratio | 1.16 [1.08, 1.23] | 1.15 [1.08, 1.23] |
| 實質的 odds ratio | 1.25 [1.12, 1.39] | 1.24 [1.12, 1.38] |
| 係數差（象徵 − 實質） | −0.076 [−0.169, 0.016] | −0.074 [−0.168, 0.020] |
| 機率變化，象徵／實質（百分點） | 2.6／1.7 | 2.6／1.7 |
| 安慰劑（下一年新揭露），象徵／實質 | 0.044／0.079 | 0.042／0.076 |
| 安慰劑（累計到下一年），象徵／實質 | 0.229／0.111 | 0.227／0.108 |

各版本中 Figure 4 的「Without largest industries」差得較多：重跑的實質係數是 0.108 [−0.017, 0.233]，區間包含 0，圖上則不包含，原因沒有查明。象徵係數在每個版本都沒有超過實質係數，和報告一致。

**Table 6 的驗證集**：Luna–Muse 用留存的定版標籤算是 88.9%，報告初稿誤植為 90.2%（那是 Muse–Nemotron 的值），2026-12-23 已改正。Qwen4 在驗證集 153 段的原始輸出沒有留存，所以 88.9%（對 Luna）和 92.2%（對 Muse）無法重算。

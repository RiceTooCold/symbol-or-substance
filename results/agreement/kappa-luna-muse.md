# Cohen's kappa：Muse vs Luna（全量 v7）

輸入：`muse-v7/labels.csv`（49,086）、`luna-v7/labels-forced.csv`（49,086），以 passage\_id 合併 n \= 49,086。 主標籤依 docs/llm-pilot.md：`ai_claim` 用 substance，其餘用 category。substance、content\_type、status、anchor\_types 只算兩個模型都判 `ai_claim` 的段落。 95% CI 為 bootstrap 1000 次百分位。

## 全部（n \= 49,086；兩者皆 ai\_claim 24,590）

| 欄位 | n | 一致比例 | κ | 95% CI |
| :---- | :---- | :---- | :---- | :---- |
| 主標籤 | 49,086 | 89.4% | 0.831 | 0.827–0.835 |
| category | 49,086 | 93.4% | 0.872 | 0.868–0.876 |
| substance | 24,590 | 91.9% | 0.803 | 0.795–0.812 |
| content\_type | 24,590 | 91.2% | 0.872 | 0.868–0.877 |
| status | 24,590 | 92.9% | 0.716 | 0.704–0.728 |
| anchor\_types（集合） | 24,590 | 87.8% | 0.745 | 0.737–0.753 |

混淆表（列 Muse、欄 Luna）

### 主標籤

| Muse ↓ / Luna → | ai\_mention | not\_ai | substantive | symbolic |
| :---- | ----: | ----: | ----: | ----: |
| ai\_mention | 20479 | 127 | 99 | 1425 |
| not\_ai | 21 | 786 | 12 | 2 |
| substantive | 241 | 106 | 6138 | 838 |
| symbolic | 1167 | 31 | 1155 | 16459 |

### category

| Muse ↓ / Luna → | ai\_claim | ai\_mention | not\_ai |
| :---- | ----: | ----: | ----: |
| ai\_claim | 24590 | 1408 | 137 |
| ai\_mention | 1524 | 20479 | 127 |
| not\_ai | 14 | 21 | 786 |

### substance

| Muse ↓ / Luna → | substantive | symbolic |
| :---- | ----: | ----: |
| substantive | 6138 | 838 |
| symbolic | 1155 | 16459 |

### content\_type

| Muse ↓ / Luna → | governance | internal\_process | investment\_strategy | product | risk |
| :---- | ----: | ----: | ----: | ----: | ----: |
| governance | 650 | 30 | 22 | 23 | 16 |
| internal\_process | 19 | 2759 | 197 | 335 | 21 |
| investment\_strategy | 9 | 117 | 2242 | 291 | 12 |
| product | 15 | 185 | 169 | 10408 | 21 |
| risk | 93 | 151 | 100 | 342 | 6363 |

### status

| Muse ↓ / Luna → | in\_use | not\_stated | pilot | plan |
| :---- | ----: | ----: | ----: | ----: |
| in\_use | 20367 | 623 | 13 | 534 |
| not\_stated | 102 | 787 | 1 | 39 |
| pilot | 14 | 1 | 76 | 6 |
| plan | 294 | 117 | 3 | 1613 |

### anchor\_types（集合）

| Muse ↓ / Luna → | (none) | governance\_body | governance\_body,named\_counterparty | governance\_body,named\_counterparty,named\_system | governance\_body,named\_counterparty,policy | governance\_body,named\_counterparty,specified\_task | governance\_body,named\_system | governance\_body,named\_system,number | governance\_body,named\_system,number,policy,specified\_task | governance\_body,named\_system,specified\_task | governance\_body,number | governance\_body,number,policy,specified\_task | governance\_body,policy | governance\_body,policy,specified\_task | governance\_body,specified\_task | named\_counterparty | named\_counterparty,named\_system | named\_counterparty,named\_system,number | named\_counterparty,named\_system,number,specified\_task | named\_counterparty,named\_system,specified\_task | named\_counterparty,number | named\_counterparty,number,specified\_task | named\_counterparty,specified\_task | named\_system | named\_system,number | named\_system,number,policy | named\_system,number,policy,specified\_task | named\_system,number,specified\_task | named\_system,policy | named\_system,policy,specified\_task | named\_system,specified\_task | number | number,policy | number,specified\_task | policy | policy,specified\_task | specified\_task |
| :---- | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: |
| (none) | 16459 | 76 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 3 | 37 | 4 | 0 | 0 | 0 | 1 | 0 | 0 | 443 | 0 | 0 | 0 | 1 | 0 | 0 | 26 | 57 | 0 | 5 | 100 | 0 | 399 |
| governance\_body | 14 | 198 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 16 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 2 |
| governance\_body,named\_counterparty,policy | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,named\_system | 0 | 2 | 0 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,named\_system,number | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,named\_system,number,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,named\_system,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| governance\_body,number | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,number,policy | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,policy | 2 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 49 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 5 | 0 | 0 |
| governance\_body,policy,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,specified\_task | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| named\_counterparty | 32 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 339 | 8 | 0 | 0 | 1 | 5 | 0 | 10 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 3 |
| named\_counterparty,named\_system | 5 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 7 | 21 | 0 | 0 | 1 | 0 | 0 | 0 | 20 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| named\_counterparty,named\_system,number | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4 | 2 | 8 | 1 | 0 | 2 | 1 | 0 | 3 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| named\_counterparty,named\_system,number,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 4 | 4 | 1 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| named\_counterparty,named\_system,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 1 | 13 | 0 | 0 | 2 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 1 |
| named\_counterparty,number | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 110 | 1 | 5 | 1 | 0 | 240 | 8 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 |
| named\_counterparty,number,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 1 | 0 | 10 | 9 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| named\_counterparty,specified\_task | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 | 0 | 4 | 0 | 0 | 26 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| named\_system | 382 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 1750 | 24 | 0 | 0 | 12 | 10 | 1 | 122 | 2 | 0 | 0 | 3 | 0 | 12 |
| named\_system,number | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 15 | 118 | 0 | 0 | 14 | 0 | 0 | 2 | 12 | 0 | 2 | 0 | 0 | 0 |
| named\_system,number,policy | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| named\_system,number,policy,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| named\_system,number,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 9 | 0 | 0 | 51 | 0 | 0 | 7 | 1 | 0 | 0 | 0 | 0 | 0 |
| named\_system,policy | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| named\_system,specified\_task | 47 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 148 | 5 | 0 | 0 | 42 | 0 | 1 | 679 | 0 | 0 | 3 | 0 | 0 | 94 |
| number | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 5 | 0 | 0 | 1 | 0 | 0 | 1 | 227 | 0 | 9 | 0 | 0 | 6 |
| number,policy | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| number,specified\_task | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 3 | 0 | 0 | 0 | 18 | 0 | 44 | 0 | 0 | 9 |
| policy | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 125 | 0 | 0 |
| policy,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| specified\_task | 279 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 39 | 8 | 0 | 15 | 2 | 5 | 1200 |

## 排除 Luna quote\_verified=false（n \= 49,073；兩者皆 ai\_claim 24,579）

| 欄位 | n | 一致比例 | κ | 95% CI |
| :---- | :---- | :---- | :---- | :---- |
| 主標籤 | 49,073 | 89.4% | 0.831 | 0.827–0.835 |
| category | 49,073 | 93.4% | 0.872 | 0.868–0.876 |
| substance | 24,579 | 91.9% | 0.803 | 0.794–0.811 |
| content\_type | 24,579 | 91.2% | 0.872 | 0.868–0.877 |
| status | 24,579 | 92.9% | 0.716 | 0.704–0.727 |
| anchor\_types（集合） | 24,579 | 87.8% | 0.745 | 0.737–0.753 |

混淆表（列 Muse、欄 Luna）

### 主標籤

| Muse ↓ / Luna → | ai\_mention | not\_ai | substantive | symbolic |
| :---- | ----: | ----: | ----: | ----: |
| ai\_mention | 20478 | 127 | 99 | 1424 |
| not\_ai | 21 | 786 | 12 | 2 |
| substantive | 241 | 106 | 6136 | 838 |
| symbolic | 1167 | 31 | 1155 | 16450 |

### category

| Muse ↓ / Luna → | ai\_claim | ai\_mention | not\_ai |
| :---- | ----: | ----: | ----: |
| ai\_claim | 24579 | 1408 | 137 |
| ai\_mention | 1523 | 20478 | 127 |
| not\_ai | 14 | 21 | 786 |

### substance

| Muse ↓ / Luna → | substantive | symbolic |
| :---- | ----: | ----: |
| substantive | 6136 | 838 |
| symbolic | 1155 | 16450 |

### content\_type

| Muse ↓ / Luna → | governance | internal\_process | investment\_strategy | product | risk |
| :---- | ----: | ----: | ----: | ----: | ----: |
| governance | 650 | 30 | 22 | 23 | 16 |
| internal\_process | 19 | 2758 | 197 | 335 | 21 |
| investment\_strategy | 9 | 117 | 2242 | 291 | 12 |
| product | 15 | 185 | 169 | 10401 | 21 |
| risk | 93 | 150 | 100 | 342 | 6361 |

### status

| Muse ↓ / Luna → | in\_use | not\_stated | pilot | plan |
| :---- | ----: | ----: | ----: | ----: |
| in\_use | 20358 | 623 | 13 | 534 |
| not\_stated | 102 | 787 | 1 | 39 |
| pilot | 14 | 1 | 76 | 6 |
| plan | 294 | 117 | 3 | 1611 |

### anchor\_types（集合）

| Muse ↓ / Luna → | (none) | governance\_body | governance\_body,named\_counterparty | governance\_body,named\_counterparty,named\_system | governance\_body,named\_counterparty,policy | governance\_body,named\_counterparty,specified\_task | governance\_body,named\_system | governance\_body,named\_system,number | governance\_body,named\_system,number,policy,specified\_task | governance\_body,named\_system,specified\_task | governance\_body,number | governance\_body,number,policy,specified\_task | governance\_body,policy | governance\_body,policy,specified\_task | governance\_body,specified\_task | named\_counterparty | named\_counterparty,named\_system | named\_counterparty,named\_system,number | named\_counterparty,named\_system,number,specified\_task | named\_counterparty,named\_system,specified\_task | named\_counterparty,number | named\_counterparty,number,specified\_task | named\_counterparty,specified\_task | named\_system | named\_system,number | named\_system,number,policy | named\_system,number,policy,specified\_task | named\_system,number,specified\_task | named\_system,policy | named\_system,policy,specified\_task | named\_system,specified\_task | number | number,policy | number,specified\_task | policy | policy,specified\_task | specified\_task |
| :---- | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: | ----: |
| (none) | 16450 | 76 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 3 | 37 | 4 | 0 | 0 | 0 | 1 | 0 | 0 | 443 | 0 | 0 | 0 | 1 | 0 | 0 | 26 | 57 | 0 | 5 | 100 | 0 | 399 |
| governance\_body | 14 | 198 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 16 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 2 |
| governance\_body,named\_counterparty,policy | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,named\_system | 0 | 2 | 0 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,named\_system,number | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,named\_system,number,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,named\_system,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| governance\_body,number | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,number,policy | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,policy | 2 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 49 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 5 | 0 | 0 |
| governance\_body,policy,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| governance\_body,specified\_task | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| named\_counterparty | 32 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 339 | 8 | 0 | 0 | 1 | 5 | 0 | 10 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 3 |
| named\_counterparty,named\_system | 5 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 7 | 21 | 0 | 0 | 1 | 0 | 0 | 0 | 20 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| named\_counterparty,named\_system,number | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4 | 2 | 8 | 1 | 0 | 2 | 1 | 0 | 3 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| named\_counterparty,named\_system,number,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 4 | 4 | 1 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 |
| named\_counterparty,named\_system,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 1 | 13 | 0 | 0 | 2 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 1 |
| named\_counterparty,number | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 110 | 1 | 5 | 1 | 0 | 240 | 8 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 |
| named\_counterparty,number,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 1 | 0 | 10 | 9 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| named\_counterparty,specified\_task | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 | 0 | 4 | 0 | 0 | 26 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| named\_system | 382 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 1750 | 24 | 0 | 0 | 12 | 10 | 1 | 122 | 2 | 0 | 0 | 3 | 0 | 12 |
| named\_system,number | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 15 | 118 | 0 | 0 | 14 | 0 | 0 | 2 | 12 | 0 | 2 | 0 | 0 | 0 |
| named\_system,number,policy | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| named\_system,number,policy,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| named\_system,number,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 9 | 0 | 0 | 51 | 0 | 0 | 7 | 1 | 0 | 0 | 0 | 0 | 0 |
| named\_system,policy | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| named\_system,specified\_task | 47 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 148 | 5 | 0 | 0 | 42 | 0 | 1 | 678 | 0 | 0 | 3 | 0 | 0 | 94 |
| number | 40 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 5 | 0 | 0 | 1 | 0 | 0 | 1 | 227 | 0 | 9 | 0 | 0 | 6 |
| number,policy | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| number,specified\_task | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 3 | 0 | 0 | 0 | 18 | 0 | 44 | 0 | 0 | 9 |
| policy | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 125 | 0 | 0 |
| policy,specified\_task | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |
| specified\_task | 279 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 39 | 8 | 0 | 15 | 2 | 5 | 1199 |

&nbsp;
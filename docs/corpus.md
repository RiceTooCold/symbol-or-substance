# 年報語料：章節、段落與 AI 字典

`uv run python -m symsub.corpus passages` 把下載好的年報切成段落，對應章節，留下命中 AI 字典的段落。程式在 `src/symsub/corpus.py`，規則有改就同步改這份文件。

## 產出

寫到 `data/corpus/`。GitHub release `final-report` 的 `data.tar.gz` 裡，這個路徑是 12 家試作版，全量版在 `data/classification/full/corpus/`。

**`passages.csv`**：FY2022–FY2025 命中字典的段落，一列一段。

| 欄位 | 內容 |
|---|---|
| `passage_id` | `{accession}-{序號}`，序號是該份年報所有段落（含沒命中的）的流水號 |
| `cik`、`fy`、`form`、`accession` | 年報識別 |
| `document`、`document_type` | 段落所在的檔案與類型（如 `10-K`、`EX-99.1`） |
| `section` | `business`／`risk_factors`／`cybersecurity`／`mdna`／`other`，對照見下 |
| `heading` | 決定章節的那個標題原文，供檢查 |
| `text` | 段落原文，不遮公司名稱；合併的部分以換行分隔 |
| `prev_text`、`next_text` | 同一檔案內的前一段、後一段（同樣是合併後的段落） |
| `ai_terms` | 命中的字典詞，`;` 分隔 |
| `kind` | `para` 一般段落；`list` 引言加條列合成的一段；`bullet` 清單太長沒合併的單一項目 |
| `n_items` | `list` 合併了幾個項目 |
| `list_id` | `bullet` 所屬清單的代號，同一清單相同；引言段也帶同一個代號 |

**`passage_filings.csv`**：每份年報一列（含 FY2019–FY2021），記錄有沒有命中（`ai_hit`）、命中段數、各章節字數、各字典詞命中次數，以及章節是怎麼切的（`section_method`）。FY2019–2021 只用這張表判斷是不是首次揭露。`status` 為 `no_documents` 的是沒下載到檔案，算缺漏，不算沒有揭露。

## 段落怎麼切

HTML 先拆成區塊：一個段落、一個清單項目或一張表格各是一塊。頁碼、「Table of Contents」連結和每頁重複的頁首頁尾會去掉。區塊再依序合併成段落：

1. **跨頁的段落接回去**：上一段沒有句末標點、這一段小寫開頭，就是被分頁切斷的同一段。
2. **自成一段的標題併進下一段**：整塊幾乎都是粗體或斜體（≥90% 字元）、不超過 500 字、下一塊不是標題，就併進下一段。風險因子的粗體標題因此和第一段內文合成一段，標題不會單獨被算成一段。Item 標題和章節標題不併。
3. **條列合成一段**：連續的清單項目（`•`、`●` 等符號開頭，或 `<li>`）合成一段；如果前一段以冒號結尾（「…include the following:」），連同這段引言一起合併。合併後超過 4,000 字的清單不合併，各項目各自一段，用 `list_id` 標出同一份清單，之後可以視需要合併計數。

段落原文照 HTML 的文字，只把連續空白縮成一個空格；`<li>` 項目沒有符號時補上 `• `。

## 章節對照

| 章節 | 10-K | 20-F | 40-F |
|---|---|---|---|
| `business` | Item 1 | Item 4 | 年度資訊表（AIF）的 General Development of the Business、Description of the Business |
| `risk_factors` | Item 1A | Item 3.D | AIF 或 MD&A 的 Risk Factors |
| `cybersecurity` | Item 1C | Item 16K | 無（40-F 沒有這一項，AIF 裡的 Cybersecurity 是風險因子的小標） |
| `mdna` | Item 7、EX-13 的 MD&A | Item 5 | MD&A 附件（EX-99.x） |
| `other` | 其餘 Item、封面、Item 1 之前的內容（含風險因子摘要、前瞻性陳述） | 其餘 Item | 主文件、財報、AIF 其他章節 |

- **10-K、20-F 主文件**用 Item 標題切。標題要在區塊開頭，短於 200 字；比較長的區塊，Item 編號後面要接標點（`ITEM 1C. CYBERSECURITYOur...` 這種標題和內文黏在一起的也算），因此「Item 7 of this report」這類交互參照不會被當成標題。多列的目錄表格不算。
- **20-F 的風險因子**：Item 3 底下的「D. Risk Factors」「3.D Risk Factors」，或 Item 3 底下單獨一行的粗體「Risk Factors」，到下一個 Item 為止。
- 主文件找不到 3 個以上 Item 標題時，改用下面的具名標題（`section_method` 記為 `named_fallback`）。
- **40-F 附件、EX-13** 沒有 Item 編號，用具名標題：只有頂層標題（Risk Factors、Description of the Business、Dividends、Audit Committee…，完整清單在 `NAMED_HEADINGS`）會切換章節，小標不會。文件標題是 Management's Discussion and Analysis 的附件，整份預設為 `mdna`。

## AI 字典

段落只要命中一個詞就留下。分類（自身 AI／外部環境／非 AI）交給 codebook，所以字典寧可多抓，誤判由分類的「非 AI」類別吸收；但只收本身就指 AI 的詞。

| 詞 | 比對方式 |
|---|---|
| artificial intelligence | 不分大小寫，含 artificial-intelligence |
| AI | 大寫；含 `A.I.`、`AI-powered`；前後不能接字母，排除 SAID、AIG |
| GenAI、Gen AI | 不分大小寫 |
| machine learning、deep learning、neural network | 不分大小寫 |
| ML | 大寫，前後不接字母；排除 `ml`（毫升） |
| natural language processing／understanding／generation、NLP | NLP 限大寫 |
| large language model、LLM | LLM 限大寫且不含點，排除法學碩士 `LL.M.` |
| foundation model、computer vision、chatbot、ChatGPT、OpenAI、agentic | 不分大小寫 |

**刻意不收**：algorithm（多指法規或交易演算法）、autonomous（自動駕駛卡車、無人機）、robotic process automation、intelligent automation、predictive analytics、automation、smart。12 家試作中，這些詞在命中字典的段落之外多半與 AI 無關；但 Suncor 的自動駕駛礦用卡車（autonomous haulage）和 Workhorse 的自主飛行無人機是灰色地帶，要不要算 AI 待研究組決定，現在不收。

**縮寫檢查**（12 家試作，FY2022–2025）：大寫 AI 的 1,100 多次命中，抽查各公司都是指人工智慧；ML 只出現在 Wipro，都與 AI 並列；LLM 只出現在 SS&C，都是大型語言模型；NLP 沒有出現。全量跑完後要再抽查只靠縮寫命中的段落。

**沒命中的年報**：要抽查有沒有漏抓（提案 3.6）。試作中 14 份 FY2022–2025 年報沒有命中，用上面刻意不收的詞搜尋，只找到 Suncor 的 autonomous haulage 和 Workhorse 的無人機兩處灰色地帶。

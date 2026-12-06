# Codebook: AI disclosure in annual reports

This codebook is the single source for both human coders and the LLM classifier. Scope and definitions follow `DECISIONS.md` and section 3.5 of `docs/proposal.pdf`; if they disagree with this file, they win and this file is fixed.

## What is coded

**Unit.** One paragraph from a 10-K, 20-F or 40-F that matched the AI keyword dictionary. Each paragraph gets one label and is counted once. A risk-factor heading that stands as its own paragraph is merged with the paragraph that follows it when paragraphs are extracted, so a heading is never coded alone.

**Input shown to the coder.**
- `TARGET`: the paragraph to code.
- `CONTEXT`: the paragraph before and the paragraph after, for reference only. Code `TARGET`. Use `CONTEXT` only to resolve what a pronoun ("we", "it", "these capabilities") or an abbreviation refers to. An anchor counts only if it appears in `TARGET` itself.
- `SECTION`: where the paragraph sits, mapped across forms: `business`, `risk_factors`, `cybersecurity`, `mdna`, `other`.

**Input deliberately hidden.** The firm's name (replaced by "the Company" where it refers to the firm; product names are left as written), its industry and ring, and the fiscal year. Only the filer's identity is hidden: names of products, partners, vendors and acquired firms stay, because they can be anchors. The label must come from the text, not from what the coder already believes about the firm or what the hypotheses predict.

**What a label means.** A label describes what the paragraph says, not whether it is true. Whether a claim can actually be confirmed outside the filing is checked later in the verifiability audit, which never changes a label.

## Decision tree

Answer the questions in order. Stop at the first terminal label.

```mermaid
flowchart TD
  Q1{"Q1. Does TARGET refer to<br>artificial intelligence?"}
  Q1 -- no --> NA[not_ai]
  Q1 -- yes --> Q2{"Q2. Is the AI the Company's own:<br>its use, product, investment,<br>governance, or risk from its own AI?"}
  Q2 -- no --> EX[external_ai]
  Q2 -- yes --> Q3{"Q3. Does TARGET contain at least one<br>anchor about the Company's own AI?"}
  Q3 -- yes --> SUB["own_ai + substantive"]
  Q3 -- no --> SYM["own_ai + symbolic"]
  SUB --> T[Then code content_type and status]
  SYM --> T
```

## Q1. Is it about AI?

### Label: `not_ai`

**Definition.** The keyword match does not refer to artificial intelligence.

**Clarification.** Includes abbreviations and names that only look like AI terms.

**Negative clarification.** A passing or generic mention of AI is still AI; code it under Q2 and Q3, not here. Machine learning, generative AI, large language models and other branches of AI are AI.

**Positive examples** (synthetic):
- "Our LLM-qualified tax counsel reviewed the transaction." *LLM means Master of Laws.*
- "AI Partners Fund III, an affiliate of the general partner, holds 4% of our units." *A fund name.*
- "AI content in the formulation rose to 12%." *`CONTEXT` defines AI as active ingredient.*

**Negative example** (synthetic):
- "We may not keep pace with developments in AI." *This refers to AI; continue to Q2.*

## Q2. Is it the Company's own AI?

### Label: `own_ai`

**Definition.** The AI in `TARGET` belongs to the Company: AI it uses, sells, builds, invests in or governs, or risk that arises from its own AI.

**Clarification.**
- AI from a vendor that the Company deploys counts as its own use ("we rolled out a third-party coding assistant to our engineers"). This differs from a vendor using AI inside a service it delivers to the Company, which is `external_ai`.
- Employees' use of AI tools at work counts, sanctioned or not.
- Building the Company's own AI workforce counts as investment: hiring AI engineers or data scientists, training employees in AI.
- AI in the Company's products or services counts, including hardware or services that `TARGET` describes as built for AI workloads (AI accelerators, memory or networking designed for AI, cloud capacity offered for AI training). The test is whether the text ties AI to what the offering is or does, not to who buys it.
- An AI acquisition or investment that the Company announces or completes is own AI (`investment_strategy`). The target's or investee's own AI becomes the Company's only once the Company owns, uses or sells it.
- Risk counts when the Company's own AI is the source: errors in its AI products, liability from its own AI use, compliance obligations triggered by its own AI.
- Statements of intent ("we plan to use AI") are own AI; Q3 and `status` handle how concrete they are.

**Negative clarification.**
- AI used by customers, suppliers, competitors or the industry, when the Company's own offering is not AI.
- Demand from the AI market for products that the text does not describe as built for AI ("AI data-center growth increased demand for our power equipment"; "we lease data-center space to AI customers").
- AI regulation or AI trends in general, without the Company's own AI as the subject.
- An affiliate's, partner's or investee's AI products, when `TARGET` is about those products rather than the Company's transaction, and the Company does not use or sell them.
- Statements that the Company does not use or offer AI ("we do not currently use AI in our products"). They disclose no AI activity, so they stay out of Q.
- AI used by attackers or other bad actors (AI-generated phishing, deepfakes).
- A person's AI expertise or past AI roles, as in director and officer biographies, unless `TARGET` says the person is responsible for AI at the Company.
- Competition for AI talent in the labor market ("we compete for employees with AI skills"), unless `TARGET` says what the Company itself is hiring or training.
- AI with no owner stated: "the use of AI", "developments in AI", "the spread of generative AI", "we may not keep pace with AI". Own AI needs `TARGET` to attribute the AI to the Company (we, our, the Company, or its products), directly or through a pronoun that `CONTEXT` resolves. A risk to the Company is not the same as the Company's AI.

### Label: `external_ai`

**Definition.** `TARGET` refers to AI, but the AI belongs to others or to the environment the Company operates in. A vendor's AI tool that the Company itself deploys is not external.

**Clarification.** Covers competitors', customers', suppliers' and attackers' AI, general AI risk to the industry, AI regulation in general, macro trends, demand driven by others' AI, individuals' AI background, competition for AI talent, AI with no owner stated, and statements that the Company does not use AI.

**Negative clarification.** If the Company's own AI is also present, choose `own_ai`.

**Examples** (synthetic):

| Passage | Label | Why |
|---|---|---|
| "Competitors that adopt AI faster than we do could gain cost advantages." | `external_ai` | The AI belongs to competitors |
| "Growth in AI data centers increased demand for our transformers and switchgear." | `external_ai` | The demand is AI-driven, but the products are not AI-specific |
| "Proposed AI regulations, such as the EU AI Act, may change how technology is regulated." | `external_ai` | General regulation |
| "If the AI features in our underwriting platform produce biased results, we could face regulatory action." | `own_ai` | Risk from the Company's own AI |
| "Our accelerators are designed to train large AI models." | `own_ai` | A product built for AI |
| "Our liquid-cooling units are designed for high-density AI server racks." | `own_ai` | The text says the product is built for AI |
| "Our power systems serve data centers, including those running AI workloads." | `external_ai` | The product is general; AI is where customers use it |
| "We use a third-party generative AI tool to draft customer-service replies." | `own_ai` | Own use of a vendor's AI |
| "Threat actors increasingly use AI to craft convincing phishing emails targeting our employees." | `external_ai` | Attackers' AI |
| "Ms. Reyes previously led the machine-learning research group at a global software company." | `external_ai` | A director's background, not the Company's AI |
| "Results may vary with shifts in the technology landscape such as AI." | `external_ai` | No owner of the AI is stated |
| "Our staff may lack the skills that future AI tools will demand." | `external_ai` | A risk to the Company, but no AI of the Company's is stated |
| "Our increasing use of AI in our operations may expose us to new cyber risks." | `own_ai` | "Our use" attributes the AI to the Company |

## Q3. Substantive or symbolic?

### Label: `substantive`

**Definition.** `TARGET` contains at least one **anchor**: a concrete detail about the Company's own AI that an outside reader could in principle check.

**Anchor types** (`anchor_types`; list every type present):

| Type | What qualifies | Example (synthetic) |
|---|---|---|
| `named_system` | An AI system, product, model or tool called by its proper name (product name, model name, version), own or vendor-supplied, tied to the Company's activity. "Itself AI" means the name or `TARGET` presents it as an AI model, assistant, agent or AI feature. A named product or platform that is not itself AI counts only when `TARGET` says what the AI does in it ("Ledgerline uses machine learning to flag duplicate invoices"); an AI label on the name does not ("the AI-native Ledgerline platform") | "our Atlas forecasting model" |
| `specified_task` | A task the AI performs, stated so it can be restated as "the AI does X to Y" with a specific operation (detect, forecast, classify, recommend, generate) on a specific object (transactions, store demand, images); applies to products as well as internal processes. Task names in a list count ("churn prediction, invoice matching") | "machine-learning models score each card transaction for fraud in real time" |
| `number` | A numeric quantity that measures the Company's AI itself: spending, users, share, count, sales of an AI offering, the price of an AI acquisition, or a stated result of the Company's AI (accuracy, time saved, volume processed) | "AI-assisted tools are used by 12,000 employees" |
| `governance_body` | A specific committee, named officer or role, or dedicated team stated to oversee or run the Company's AI | "the Audit Committee oversees our AI risk program" |
| `policy` | An AI-specific policy or framework the Company adopted, either named or with at least one of its provisions stated | "we adopted an AI acceptable-use policy that prohibits entering client data" |
| `named_counterparty` | A named counterparty in a signed or completed AI transaction: acquisition, investment, license, or purchase or supply contract | "we acquired Lumen Analytics, a computer-vision company" |

**Clarification.**
- One anchor is enough. A paragraph that mixes broad rhetoric with one anchor is `substantive`.
- Plans and pilots can be substantive if they carry an anchor ("we will invest $50 million in an AI underwriting system in 2025"). How far along it is goes in `status`, not here.
- Risk paragraphs can be substantive ("our Atlas model could produce inaccurate forecasts").

**Negative clarification.** These are not anchors on their own:
- The words AI, machine learning or generative AI themselves.
- Generic categories: "AI-powered tools", "our AI capabilities", "advanced analytics".
- Generic operations on generic objects: "analyze data", "improve targeting", "enhance customer insights", "optimize operations".
- A product, platform or business-unit name with no AI tied to it in `TARGET`, or with only an AI label: "AI-native", "AI-powered", "infused with AI", "uses AI, machine learning and analytics to drive efficiency".
- Technology types, which are not proper names: "large language models", "neural networks", "computer vision", "our AI chatbot".
- A business area or a goal without what the AI does: "we use AI in our operations", "AI across our supply chain", "AI in claims handling to support faster decisions".
- A named partner in a collaboration, memorandum or exploration with no signed transaction ("a memorandum with Brightwell Systems on possible uses of AI").
- Dates and years ("since 2024").
- Vague quantities ("several pilots", "millions of dollars", "a significant number of employees").
- Numbers that are not about the Company's AI (total revenue, total R&D), including totals that merely include AI ("capital expenditures of $2.3 billion, including technology and AI").
- The Board of Directors or "management" in general, or a body that oversees a list of risks with AI as one item.
- A statement that policies exist, with no name and no provision ("we have policies to promote responsible AI use"). A provision is a rule about how the Company's AI is built, used or checked; monitoring or complying with laws is not one.
- The name of a law or regulation (the EU AI Act), even when it applies to the Company.
- A third-party product named without the Company's own activity ("tools such as ChatGPT could disrupt our industry").

### Label: `symbolic`

**Definition.** `TARGET` refers to the Company's own AI but contains no anchor.

**Examples** (synthetic):

| Passage | Label | Why |
|---|---|---|
| "We are leveraging AI to transform how we serve customers." | `symbolic` | Intent and rhetoric, no anchor |
| "Our strategy includes investments in e-commerce, technology and artificial intelligence." | `symbolic` | AI is one item in a list |
| "Our use of AI may expose us to reputational and legal risk." | `symbolic` | Own AI risk without an anchor |
| "We use AI in our operations to improve efficiency." | `symbolic` | A business area without what the AI does |
| "Machine-learning models route each service request to the best-qualified agent." | `substantive` | `specified_task` |
| "Our models handle churn prediction, invoice matching and shelf-gap detection." | `substantive` | `specified_task`: each item says what the AI does |
| "We use AI in claims handling to support faster decisions." | `symbolic` | A business area and a goal, not what the AI does |
| "We launched Scribewell, a generative AI drafting assistant, across our productivity suite." | `substantive` | `named_system` |
| "Ledgerline, our AI-powered accounting platform, helps clients close their books faster." | `symbolic` | Ledgerline is not itself AI, and the text gives only an AI label and a goal |
| "Our board's Technology Committee reviews AI risks each quarter." | `substantive` | `governance_body` |
| "Since 2024 we have been exploring generative AI across several functions." | `symbolic` | A year is not an anchor |
| "Our proprietary large language models power our platform." | `symbolic` | A technology type, not a name |
| "Our directors and executive team oversee enterprise risks such as privacy, climate and AI." | `symbolic` | The Board in general, AI one item in a list |

## Then, for `own_ai` only

### `content_type`: pick the one main subject

| Value | Definition |
|---|---|
| `product` | AI in what the Company sells or provides to customers |
| `internal_process` | AI used in the Company's own operations, including general statements about using AI within the business |
| `governance` | The Company's own oversight, policies, ethics and accountability for AI. Legal obligations that the Company's AI triggers are `risk` |
| `risk` | Risk arising from the Company's own AI |
| `investment_strategy` | AI spending, R&D, acquisitions and investments, or AI strategy with no stated place of use |

Judge by what `TARGET` says about the Company's AI, not by the topic of the surrounding paragraph: a risk factor that only describes an AI capability in passing is `product` or `internal_process`.

If more than one fits, take the first that applies, in this order:
1. `risk`: the Company's AI is presented as a source of what could go wrong.
2. `governance`: the point is who is accountable or what rules apply.
3. `product` or `internal_process`: the AI is in what the Company sells, or in its own operations.
4. `investment_strategy`: none of the above.

Two boundaries:
- Reliance on AI that vendors supply to the Company, where the point is that the vendor could fail or be disrupted, is `risk`.
- A statement of AI strategy about what the Company sells to clients is `product`. An AI acquisition or investment is `investment_strategy`, even when the acquired AI is later sold.

### `status`: how far along the AI activity is

| Value | Definition | Cues |
|---|---|---|
| `in_use` | Current or completed use, or an offering already available | uses, provides, launched, deployed |
| `pilot` | A test, proof of concept, beta or limited rollout | pilot, testing, beta, proof of concept |
| `plan` | Intention, evaluation, development or future commitment | plans, intends, expects, developing, will |
| `not_stated` | The paragraph does not say how far along the AI activity is | |

Apply in order:
1. `content_type` `governance`: always `not_stated`; status describes AI activity, not oversight.
2. If `TARGET` asserts that the Company currently uses or offers the AI, `in_use`, even inside a risk paragraph ("our use of AI may expose us to..." is `in_use`). Wording that does not assert current use is `not_stated`: "the development and use of AI may harm us", "our ability to adopt AI".
3. Modal words that describe consequences ("could harm", "may expose") do not set status. Modal or future words that describe the AI activity itself ("we may deploy", "we intend to use") mean `plan`.
4. For a transaction or spending (`investment_strategy`): completed is `in_use`; announced, signed but not closed, or budgeted is `plan`.
5. If several stages appear, take the most advanced one stated: `in_use`, then `pilot`, then `plan`.

## `evidence`

The shortest exact substring of `TARGET` that supports the label:
- For `substantive`: the shortest substring containing every anchor listed in `anchor_types`.
- For `symbolic`: the substring mentioning the Company's AI.
- For `external_ai` and `not_ai`: the substring that shows why.

It must appear verbatim in `TARGET` (compared after collapsing whitespace), so it can be checked by program. The verifiability audit uses the anchor in this substring as the thing to look up.

## `needs_review`

Set to `true`, with a one-line `review_note`, when the coder cannot decide. This should be rare and is expected only when:
- `CONTEXT` does not settle whose AI it is (Q2), or
- `TARGET` is garbled (parsing errors, table fragments).

Not finding an anchor is not a reason for review: that is `symbolic` by definition. A flagged paragraph still gets a best guess in every other field. Flagged paragraphs are resolved by adjudication, and the final data keeps no undecided label.

## Output fields

| Field | Values | When empty |
|---|---|---|
| `category` | `own_ai`, `external_ai`, `not_ai` | Never |
| `substance` | `substantive`, `symbolic` | `null` unless `own_ai` |
| `anchor_types` | list from the anchor table | `[]` unless `substantive` |
| `content_type` | see above | `null` unless `own_ai` |
| `status` | see above | `null` unless `own_ai` |
| `evidence` | exact substring of `TARGET` | Never |
| `needs_review` | `true` / `false` | Never |
| `review_note` | one line | `null` unless `needs_review` is `true` |

Every record must satisfy, and can be checked by program:
- `substance` is `substantive` exactly when `anchor_types` is not empty.
- If `category` is not `own_ai`, then `substance`, `content_type` and `status` are `null` and `anchor_types` is `[]`.

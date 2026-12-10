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

Answer the questions in order. Stop at the first terminal label. At Q3 the coder does not choose `substantive` or `symbolic`: it answers the anchor checklist, and the label follows by rule.

```mermaid
flowchart TD
  Q1{"Q1. Does TARGET refer to<br>artificial intelligence?"}
  Q1 -- no --> NA[not_ai]
  Q1 -- yes --> Q2{"Q2. AI claim: does TARGET claim the Company's own<br>AI use, product, investment,<br>governance, or risk from its own AI?"}
  Q2 -- no --> EX[ai_mention]
  Q2 -- yes --> Q3["Q3. Anchor checklist: for each anchor type,<br>quote it from TARGET or answer null"]
  Q3 -- "any quote" --> SUB["ai_claim + substantive"]
  Q3 -- "all null" --> SYM["ai_claim + symbolic"]
  SUB --> T[Then code content_type and status]
  SYM --> T
```

**When unsure.** Each question has a default, so that a doubtful case gets the same answer every time:
- Q1: if the term could plausibly mean artificial intelligence, treat it as AI.
- Q2: if the claim test below is not clearly met, `ai_mention`. Set `needs_review` only when `CONTEXT` could settle it and does not.
- Q3: if a phrase is not clearly an anchor, it is not one.
- `content_type`: apply the priority order literally.
- `status`: if the stage is not clearly stated, `not_stated`.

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

## Q2. Is it an AI claim?

### Label: `ai_claim`

**Definition.** `TARGET` claims an AI activity of the Company: that it uses, sells, builds, invests in or governs AI, or bears risk from AI it uses, offers or relies on.

**Claim test.** `TARGET` is an AI claim only if the Company (we, our, the Company, its employees or its products) is the actor of an AI activity verb: use, deploy, adopt, incorporate, offer, sell, build, develop, train, acquire, invest in, hire or train staff for, oversee or govern. `TARGET` must claim that the Company is doing, has done or plans to do that activity. Wording that claims no activity is not an AI claim: hypothetical, conditional, ability, failure, mere possibility or negation ("if we fail to adopt AI", "our ability to adopt AI", "to the extent we use AI", "we may deploy AI", "the potential incorporation of AI", "we do not use AI"). Being affected by, competing with, keeping pace with, responding to or being regulated by AI that the Company is not stated to use or offer is not an AI claim ("we may not keep pace with developments in AI", "AI could disrupt our industry", "the development and use of AI may harm us"). The Company may be named directly or through a pronoun that `CONTEXT` resolves.

| Wording | Label |
|---|---|
| "we use AI to...", "our AI models may contain errors" | `ai_claim`, `in_use` |
| "we plan to / will / intend to deploy AI", "we are developing" | `ai_claim`, `plan` |
| "if we fail to adopt AI", "our ability to adopt AI", "to the extent we use AI" | `ai_mention` |
| "we may not keep pace with AI", "we do not use AI" | `ai_mention` |
| "the potential incorporation of AI", "we may deploy AI" (possible, not intended) | `ai_mention` |

**Vendor AI.** Decide by who operates the AI, not who built it.
- The Company operates or relies on a vendor's AI model, tool or service as part of its own products or operations ("we rolled out a third-party coding assistant to our engineers", "our AI features depend on third-party model providers"): an AI claim. Risk that this vendor AI fails, errs, changes terms or becomes unavailable is an AI claim, `content_type` `risk`.
- A vendor uses AI inside a service whose output it delivers to the Company, and `TARGET` does not say the Company uses that AI ("our payroll provider uses AI to process records"): `ai_mention`.

**Clarification.**
- Employees' use of AI tools at work counts, sanctioned or not.
- Building the Company's own AI workforce counts as investment: hiring AI engineers or data scientists, training employees in AI.
- AI in the Company's products or services counts, including hardware or services that `TARGET` describes as built for AI workloads (AI accelerators, memory or networking designed for AI, cloud capacity offered for AI training). The test is whether the text ties AI to what the offering is or does, not to who buys it.
- An AI acquisition or investment that the Company announces or completes is an AI claim (`investment_strategy`). The target's or investee's own AI becomes the Company's only once the Company owns, uses or sells it.
- Risk counts when it arises from AI the Company uses, offers or relies on, including vendor AI under the rule above: errors in its AI products, liability from its AI use, compliance obligations triggered by its AI, failure of AI it relies on.
- Regulation is an AI claim only when `TARGET` ties it to the Company's own AI use or offering. A law that applies to the Company generally is `ai_mention`.
- Statements of intent ("we plan to use AI", "we will deploy") are AI claims; Q3 and `status` handle how concrete they are. "May" or "potential" alone is possibility, not intent.

**Negative clarification.**
- AI used by customers, suppliers, competitors or the industry, when the Company's own offering is not AI.
- Demand from the AI market for products that the text does not describe as built for AI ("AI data-center growth increased demand for our power equipment"; "we lease data-center space to AI customers").
- AI regulation or AI trends in general, without the Company's own AI as the subject.
- An affiliate's, partner's or investee's AI products, when `TARGET` is about those products rather than the Company's transaction, and the Company does not use or sell them.
- Statements that the Company does not use or offer AI ("we do not currently use AI in our products"). They disclose no AI activity, so they stay out of Q.
- Hypothetical, conditional, ability, failure or possibility wording that claims no AI activity ("if we fail to adopt AI", "our ability to adopt AI", "to the extent we use AI, we may face claims", "we may deploy AI"). Like a negation, it discloses no activity.
- AI used by attackers or other bad actors (AI-generated phishing, deepfakes).
- A person's AI expertise or past AI roles, as in director and officer biographies, unless `TARGET` says the person is responsible for AI at the Company.
- Competition for AI talent in the labor market ("we compete for employees with AI skills"), unless `TARGET` says what the Company itself is hiring or training.
- AI with no owner stated: "the use of AI", "developments in AI", "the spread of generative AI", "we may not keep pace with AI". These fail the claim test above. A risk to the Company is not the same as the Company's AI.

### Label: `ai_mention`

**Definition.** `TARGET` refers to AI but makes no AI claim: the AI belongs to others or to the environment, or `TARGET` speaks of the Company without claiming any AI activity (hypothetical, conditional, ability, failure, possibility or negation). A vendor's AI tool that the Company itself deploys is an AI claim.

**Clarification.** Covers competitors', customers', suppliers' and attackers' AI, general AI risk to the industry, AI regulation in general, macro trends, demand driven by others' AI, individuals' AI background, competition for AI talent, AI with no owner stated, hypothetical or conditional wording about the Company, and statements that the Company does not use AI.

**Negative clarification.** If `TARGET` also makes an AI claim, choose `ai_claim`.

**Examples** (synthetic):

| Passage | Label | Why |
|---|---|---|
| "Competitors that adopt AI faster than we do could gain cost advantages." | `ai_mention` | The AI belongs to competitors |
| "Growth in AI data centers increased demand for our transformers and switchgear." | `ai_mention` | The demand is AI-driven, but the products are not AI-specific |
| "Proposed AI regulations, such as the EU AI Act, may change how technology is regulated." | `ai_mention` | General regulation |
| "If the AI features in our underwriting platform produce biased results, we could face regulatory action." | `ai_claim` | Risk from the Company's own AI |
| "Our accelerators are designed to train large AI models." | `ai_claim` | A product built for AI |
| "Our liquid-cooling units are designed for high-density AI server racks." | `ai_claim` | The text says the product is built for AI |
| "Our power systems serve data centers, including those running AI workloads." | `ai_mention` | The product is general; AI is where customers use it |
| "We use a third-party generative AI tool to draft customer-service replies." | `ai_claim` | Own use of a vendor's AI |
| "Threat actors increasingly use AI to craft convincing phishing emails targeting our employees." | `ai_mention` | Attackers' AI |
| "Ms. Reyes previously led the machine-learning research group at a global software company." | `ai_mention` | A director's background, not the Company's AI |
| "Results may vary with shifts in the technology landscape such as AI." | `ai_mention` | No owner of the AI is stated |
| "Our staff may lack the skills that future AI tools will demand." | `ai_mention` | A risk to the Company, but no AI of the Company's is stated |
| "Our increasing use of AI in our operations may expose us to new cyber risks." | `ai_claim` | "Our increasing use" claims current use by the Company |

## Q3. Substantive or symbolic?

### Label: `substantive`

**Definition.** `TARGET` contains at least one **anchor**: a concrete detail about the Company's own AI that an outside reader could in principle check.

**Anchor checklist.** For an `ai_claim` paragraph, answer every one of the six anchor types below, one at a time. For each type, either give the shortest exact substring of `TARGET` that is that anchor, or answer `null`. Answer `null` when you cannot point to such a substring, when the candidate falls under the negative clarification below, or when you are unsure. Do not decide `substantive` or `symbolic` yourself: a paragraph is `substantive` if and only if at least one answer is a quote, and `anchor_types` lists the types that have a quote. Both are derived by program.

**Anchor types:**

| Type | What qualifies | Example (synthetic) |
|---|---|---|
| `named_system` | An AI system, product, model or tool called by its proper name (product name, model name, version), own or vendor-supplied, tied to the Company's activity. "Itself AI" means the name or `TARGET` presents it as an AI model, assistant, agent or AI feature. A named product or platform that is not itself AI counts only when `TARGET` says what the AI does in it ("Ledgerline uses machine learning to flag duplicate invoices"); an AI label on the name does not ("the AI-native Ledgerline platform") | "our Atlas forecasting model" |
| `specified_task` | A task the AI performs, with both slots filled in `TARGET` (see the test below); applies to products as well as internal processes. Task names in a list count ("churn prediction, invoice matching") | "machine-learning models score each card transaction for fraud in real time" |
| `number` | A numeric quantity that measures the Company's AI itself: spending, users, share, count, sales of an AI offering, the price of an AI acquisition, or a stated result of the Company's AI (accuracy, time saved, volume processed) | "AI-assisted tools are used by 12,000 employees" |
| `governance_body` | A specific committee, named officer or role, or dedicated team stated to oversee or run the Company's AI | "the Audit Committee oversees our AI risk program" |
| `policy` | An AI-specific policy or framework the Company adopted, either named or with at least one of its provisions stated | "we adopted an AI acceptable-use policy that prohibits entering client data" |
| `named_counterparty` | A named counterparty in a signed or completed AI transaction: acquisition, investment, license, or purchase or supply contract | "we acquired Lumen Analytics, a computer-vision company" |

**`specified_task` test.** Both slots must be filled:
- **Operation:** a verb, or its noun form, that produces a specific output: detect, predict, forecast, classify, score, rank, recommend, match, route, extract, summarize, translate, transcribe, generate, draft, write. Goal verbs never fill this slot: improve, enhance, optimize, support, streamline, transform, accelerate, help, drive, power, process, manage, handle, analyze.
- **Object:** a concrete item the operation acts on, narrower than a business function: transactions, invoices, service requests, code, images, store demand, product descriptions. Business functions and abstractions do not fill it: operations, customer service, claims handling, supply chain, marketing, data, insights, decisions, efficiency, content.

Noun phrases count when both slots are present ("fraud detection", "demand forecasting", "code generation", "churn prediction"), since the compound names both the operation and its object. A compound that names a goal or area instead of an operation does not count ("anti-fraud", "fraud prevention", "risk management", "customer experience"). If either slot is missing, or only a goal is stated, it is not an anchor.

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
- Descriptions of what could go wrong with AI: inaccurate, false or biased outputs, errors or flaws in models or algorithms, rights to training data, uncertainty over intellectual property, security or privacy incidents. These describe risks, not what the AI does, and are never `specified_task`, `number` or `named_system`.
- A possible or potential future use ("the potential incorporation of AI into our systems").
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

## Then, for `ai_claim` only

### `content_type`: one value, chosen by priority

| Value | Definition |
|---|---|
| `product` | AI in what the Company sells or provides to customers |
| `internal_process` | AI used in the Company's own operations, including general statements about using AI within the business |
| `governance` | The Company's own oversight, policies, ethics and accountability for AI. Legal obligations that the Company's AI triggers are `risk` |
| `risk` | Risk arising from the Company's own AI |
| `investment_strategy` | AI acquisitions, equity investments, stated AI spending, hiring or training AI staff, or AI strategy and R&D with no stated place of use |

Consider only statements about the Company's own AI, and do not weigh which topic takes more words. `SECTION` does not decide the value: a paragraph in `risk_factors` is `risk` only if rule 1 below is met. Take the first that applies:
1. `risk`: `TARGET` states that something could go wrong because of the Company's AI, including errors, bias, security, legal or compliance exposure, failure of vendor AI it relies on, and the Company's AI efforts failing to succeed or pay off. A paragraph that describes the Company's AI without saying what could go wrong because of it is not `risk`.
2. `governance`: who oversees the Company's AI or what rules it follows.
3. `investment_strategy`: an AI acquisition, equity investment, stated AI spending or budget, or hiring or training AI staff, even when the AI will be sold or used internally.
4. `product`: AI in what customers receive or interact with, including AI strategy about what the Company sells.
5. `internal_process`: AI the Company uses to run, design, make, sell or support its business, even when the result is a product.
6. `investment_strategy`: AI strategy or R&D with no place of use stated.

### `status`: how far along the AI activity is

| Value | Definition | Cues |
|---|---|---|
| `in_use` | Current or completed use, or an offering already available | uses, provides, launched, deployed |
| `pilot` | A test, proof of concept, beta or limited rollout | pilot, testing, beta, proof of concept |
| `plan` | Intention, evaluation, development or future commitment | plans, intends, expects, developing, will |
| `not_stated` | The paragraph does not say how far along the AI activity is | |

Apply in order:
1. `content_type` `governance`: always `not_stated`; status describes AI activity, not oversight.
2. `in_use` if `TARGET` treats the Company's AI as already existing: "we use", "we incorporate", "our AI models", "our AI offerings", "[product] uses AI". This holds inside risk sentences: "our use of AI may expose us to..." and "our AI models may contain errors" are `in_use`.
3. `plan` if the AI activity itself is future or intended: "we plan", "we will", "we intend to use", "we are developing". Modal words that describe only consequences ("could harm", "may expose") do not make it `plan`.
4. `not_stated` when `TARGET` claims an AI activity but does not say how far along it is. (Conditional or hypothetical wording is not an AI claim; see Q2.)
5. For a transaction or spending (`investment_strategy`): completed is `in_use`; announced, signed but not closed, or budgeted is `plan`.
6. If several stages appear, take the most advanced one stated: `in_use`, then `pilot`, then `plan`.

## `evidence`

The shortest exact substring of `TARGET` that supports `category`:
- For `ai_claim`: the substring that makes the claim.
- For `ai_mention` and `not_ai`: the substring that shows why.

It must appear verbatim in `TARGET` (compared after collapsing whitespace), so it can be checked by program. The anchor quotes in `anchors` are checked the same way, and the verifiability audit uses them as the things to look up.

## `needs_review`

Set to `true`, with a one-line `review_note`, when the coder cannot decide. This should be rare and is expected only when:
- `CONTEXT` does not settle whose AI it is (Q2), or
- `TARGET` is garbled (parsing errors, table fragments).

Not finding an anchor is not a reason for review: that is `symbolic` by definition. A flagged paragraph still gets a best guess in every other field. Flagged paragraphs are resolved by adjudication, and the final data keeps no undecided label.

## Output fields

| Field | Values | When empty |
|---|---|---|
| `category` | `ai_claim`, `ai_mention`, `not_ai` | Never |
| `anchors` | object with all six anchor types as keys (`named_system`, `specified_task`, `number`, `governance_body`, `policy`, `named_counterparty`); each value is an exact substring of `TARGET` or `null` | every value `null` unless `ai_claim` |
| `content_type` | see above | `null` unless `ai_claim` |
| `status` | see above | `null` unless `ai_claim` |
| `evidence` | exact substring of `TARGET` | Never |
| `needs_review` | `true` / `false` | Never |
| `review_note` | one line | `null` unless `needs_review` is `true` |

Derived by program, not by the coder:
- `anchor_types`: the keys of `anchors` whose value is a quote.
- `substance`: `substantive` if `anchor_types` is not empty, otherwise `symbolic`; `null` unless `ai_claim`.

Every record must satisfy, and can be checked by program:
- Every non-null value in `anchors` and `evidence` appears verbatim in `TARGET` (after collapsing whitespace).
- If `category` is not `ai_claim`, then `content_type` and `status` are `null` and every value in `anchors` is `null`.

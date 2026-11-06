# Response to advisor comments on draft v0

Comments: `paper/reviews/zx_v0_comments.md` (39 comment IDs). Locations refer to the revised draft
(sections: §1 Introduction, §2 Related Work, §3 Framework Overview, §4 Audit, §5 Methodology,
§6 Experimental Setup, §7 Results, §8 Discussion, §9 Conclusion). No number or verdict changed; every
number in the paper is traced to `paper/numbers.json` and verified by `make paper`.

**Abstract (A1–A11).** The abstract in `main.tex` is the text registered with CMT #451 and stays
verbatim until the Nov 9 Qwen2.5-32B cutoff fixes the model count. The revised abstract addressing
A1–A11 is the pending block `paper/pending/abstract_v1.tex` (numbers traced; 1,947 plain-text
characters against an inferred CMT limit of ~1,998). It is swapped into `main.tex` and CMT together
after the cutoff.

| ID | Comment (short, verbatim) | Change made | Location |
|---|---|---|---|
| A1 | "high-stakes" | Abstract names high-stakes health and industrial-safety monitoring; §1 opens the scenario with "These applications are high-stakes." | pending abstract; §1 ¶2 |
| A2 | "need to explicitly state the benefit of doing so…" | Benefit stated: knowing which channel carries the score tells deployers whether it transfers and reviewers what to check; §1 closing paragraph on implications. | pending abstract; §1 last ¶ |
| A3 | "…brief description of the general pipeline of existing works" | One-sentence pipeline in the abstract; pipeline paragraph from the literature in §1; Figure 1(a). | pending abstract; §1 ¶3; Fig. 1 |
| A4 | "need to clarify what does this mean and what it implies" | Neighbouring-segment demonstration explained as a near-duplicate of the test item, so accuracy may reflect matching rather than reasoning, which the held-out arm measures. | pending abstract; §4 ("Two properties drive our design") |
| A5 | "need to provide definition whenever there is a new term" | Same-subject adjacency and GT-first ordering defined where introduced; channels defined in §1. | pending abstract; §1 ¶3; §4, Table 1 |
| A6 | "in what sense?" | Vague "discrepancies" phrase dropped from the abstract; each discrepancy named in Table 1 (sampling rate, digit spacing, per-label cap, judge/decoding). | pending abstract; §4 Table 1 |
| A7 | "This is usually already provided in the existing work, right?" | PI checked [1]: it reports no classical baselines (only an LLM prompting baseline). Stated in §1 positioning and §7.1: the matched-access floor is new in this line of work. | §1 ¶5; §7.1 |
| A8 | "need to clarify and justify the criteria for choosing them" | Four selection criteria: family axis at matched size, scale axis within one family, open weights pinned to revisions, single-GPU feasibility. | pending abstract; §6 "Models" |
| A9 | "clarify the purpose of meaning of this" | Purpose of pre-registration stated: to prevent post-hoc reinterpretation [van Miltenburg et al.]. | §1 approach ¶ ("To prevent post-hoc reinterpretation") |
| A10 | "so what? What would be the significant implication?" | Implications stated in the abstract and §1's closing paragraph; §9 states significance. | pending abstract; §1 last ¶; §9 |
| A11 | "need to be more specific and concrete about the major findings" | Abstract names the findings concretely (92.0% floor vs. 47.7–72.4% best prompts; +9.0 vs. −15.0 pt sign flip; family-dependent channels; three scorer-sensitive verdicts). | pending abstract |
| I1 | "this sentence is too long; break down into two" | Opening split: general idea and motivation, then concrete examples. | §1 ¶1 |
| I2 | "what purpose does this statement serve?" | Sentence removed; replaced by the scenario paragraph. | §1 ¶2 |
| I3 | "the logic is too busy here. Need to elaborate more…" | Scenario paragraph: deployment on unseen people/machines, scarce subject labels, clinical/safety costs, what an accuracy must measure. | §1 ¶2 |
| I4 | "may start with the description of a general pipeline…" | Pipeline-from-literature paragraph precedes the channels. | §1 ¶3; Fig. 1(a) |
| I5 | "may expand with more details and illustrative figures" | Each channel defined; Figure 1(a) marks where each enters the prompt (plus dashed, unevaluated domain knowledge). | §1 ¶3; Fig. 1 |
| I6 | "need concrete examples via citations" | Cited examples per channel: demonstration labels [Min], example/option order [Lu, Zhao, Zheng, Pezeshkpour], time-series reasoning [Merrill, Tan], leakage [Kapoor]. | §1 ¶4 |
| I7 | "need to define the terms and clarify the point of this statement" | Shortcut learning defined [Geirhos, Gururangan, McCoy]; the point (accuracy that does not transfer to unseen subjects) stated. | §1 ¶4 |
| I8 | "start with the objective, … define the proposed concept … positioning" | Objective → audit-then-intervene concept → how it achieves the objective → positioning against behavioural testing and audits, plus the missing matched-access reference. | §1 ¶5 |
| I9 | "precede each of these activities/efforts with respective purposes" | Five steps, each introduced by its purpose ("To locate…", "To isolate…", "To prevent…", "To separate…", "To test…"). | §1 ¶6 |
| I10 | "use complete sentences; start with 'To xxx'" | Contributions rewritten as complete "To X, we Y" sentences. | §1 Contributions |
| I11 | "This is disjoint…"; "highlight the feature and/or implications" | Two-register paragraph removed from §1; reduced to one sentence in §3; §1 now closes on implications. | §1 last ¶; §3 last sentence |
| R1 | "need to categorize existing works … conclude … with the relation/differentiator"; "more citations about auditing" | Related work in three categories, each ending with a differentiator; auditing literature added [Raji ×2, Mitchell, Dodge, Pineau, Kapoor, Bowman & Dahl]. | §2 |
| R2 | "there are many others from time series reasoning field" | Added Time-LLM, Tan et al., Merrill et al., Liu et al., Health-LLM, SensorLLM. | §2 (i) |
| R3 | "need more details, and more citations" | Shortcut learning expanded with McCoy, Gururangan, CheckList; ICL/order sensitivity with Lu, Zhao. | §2 (iii) |
| U1 | "provide an overview section before this … with a figure" | New §3 Framework Overview with Figure 1 (pipeline + audit→intervene→measure loop). | §3; Fig. 1 |
| U2 | "provide justification and logic for why you make such decision choices" | "Why this framework" (public code, recent, exercises all four channels) and "Why a pinned commit". | §4 ¶1–2 |
| U3 | "clarify that using this specific implementation … does not limit the general applicability" | Generality sentence: an illustration, not a limit; the procedure and operators apply to any pipeline that builds a text prompt from sensor data. | §4 ¶1 |
| U4 | "need to clarify briefly, maybe with a clause" | Oracle test defined in a clause (executable assertion that recomputes the property and must pass before any run). | §4 "Procedure and terms" |
| U5 | "need to define/clarify these terms" | Intervention target and logged deviation defined. | §4 "Procedure and terms" |
| U6 | "need a figure to illustrate the scaffold around the reasoning agent" | Figure 1(a) shows the scaffold (template, LLM, answer parser, score) around the model. | Fig. 1 |
| S1 | "start with an overview subsection … label them to show correspondence" | Setup opens with Table 3: hypothesis → question (purpose) → contrast → Results subsection. | §6 Table 3 |
| S2 | "practice … should be supported by citations" (Parser) | Rule-based answer extraction cited as harness practice [lm-eval harness, Biderman et al., HELM]. | §6 "Parser" |
| S3 | "practice … should be supported by citations" (Provenance) | Provenance practice cited [Pineau et al., Dodge et al.]. | §6 "Provenance" |
| E1 | "start with the findings and their interpretation before the trivial details" | Each Results subsection opens with *Finding* and *Interpretation*; standalone verdict lines moved to the master table (verbatim). | §7.1–7.4 |
| D1 | "address potential concerns … scope, constraints and tradeoffs, assumptions, limitations, implications" | Discussion restructured: what the results mean; scorer sensitivity; scope; assumptions and trade-offs; measurement limits; implications + checklist; future work. | §8 |
| D2 | "may merge with Discussion section" | Limitations merged into §8 (scope, measurement limits, hypothesis provenance). | §8 |
| C1 | "this should be addressed in the discussion"; "highlight the outcome … why people should care" | Generalisation sentence moved to §8 Future work; §9 rewritten as outcome, significance and why it matters (now includes Qwen-14B). | §8 Future work; §9 |
| L1 | "move References to after Appendix" | Appendices moved to the artifact (none remain); order is body → References → GenAI disclosure. | end matter |

Page budget: content ends on page 9 (references and the GenAI disclosure follow). Cuts applied to fund
the additions: appendices → artifact; per-verdict detail → master table; Table 1 condensed; determinism →
3 sentences; former Figure 1 (duplicated Table 5) dropped; Holm table folded into the master table;
Mistral HAR-2cls table dropped (key values in text); models table folded into §6; Table 2 condensed
(verbatim at `prereg/IDENTIFICATION.md`, tag `v0-prereg`). Kept: the window-labelings table and the §6
calibration paragraph.

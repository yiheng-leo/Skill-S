# Skill-S follow-up

Open [A/B/C](../../../../output/pdf/Skill-S-ABC.pdf) to see the original budget comparison. Page 4 uses programs the search retained. Page 9 separates changing programs from changing instances. The [portable evidence](../../../../output/Skill-S-evidence.zip) contains an offline Python checker. It needs the standard library only. The separate follow-up uses a new confirmation panel.

The portable validation reads numerical observations, never a generated program. The A/B/C archive allows recomputing the three chart series on the design, selection and progress panels at all 684 checkpoints. For the completed follow-up, the exporter also saves score records for each candidate and each survivor choice. The checker independently reconstructs the two-draw ranking criterion, verifies the best admissible merit, links retained text hashes to the final test scores and recalculates pre-write and post-write selection from visible features. A/B/C and the follow-up share the same downloadable archive path. Only completed stages are included.

Page 17 asks whether the independent creation of skill texts could explain the result. The training archive for this control contains all 18 candidates and both evaluations of each. The checker reconstructs every survivor decision and the scores of the test programs for the independent and fixed-hint controls. As an exploratory check added after seeing three seeds, independent_retrieval.csv applies the same family and nearest-case policies as on page 5. The policies use only training records and visible inputs. The choices for this extra control are reconstructed after the run. In the primary comparison the choices were saved before test implementation.

Two follow-up checks address the size of differences. Run `python -B margin_check.py` to see how many changes of winner remain when each win must exceed a minimum margin. The results in switch_margins.csv use only cases that succeeded for both methods. Page 8 displays selected thresholds from that table and reports which seeds supplied the wins. For a counterexample, `python -B packing_example.py` replays the difficult packing seed 91706 using the existing isolated runner. The archive includes the 360 action sequences. Its portable checker recalculates each cost, the Best Fit result and the original score without running generated code.

This folder keeps a separate experiment. It never replaces the original A/B/C measurements. The research question is whether changing how the agent writes one reusable skill improves the set that it learns, and whether this holds when another agent implements the instructions again.

## Start here

- [What changed and what we measured](protocol.md) describes the three development variants, the rule that picks one, the six matched confirmation seeds and the shared information provided to SkillOpt. [manifest.json](manifest.json) records input digests before development.
- [Research notes](research.md) link to the public papers and code and explain which decisions they influenced.
- [Supplementary checks](diagnostics-plan.md) cover the input specification, online bin packing and scheduling. They are separate from the main result.
- [A/B/C tables](../abc-dec15/tables/README.md) are the preceding experiments. This directory and its sibling use the same local project with a common CPU lock. The model gateway remains private and is needed only for new calls.

## How to read the results

In [the report](../../../../output/pdf/Skill-S-follow-up.pdf), page 8 works through a change of winner on two maps with the same size and capacity. It gives a third example to show why a change in the ranking need not imply a large improvement. The [within-type diagnostic](switches.md) was added after the first three confirmation seeds. We report the second three separately and count the same cases under both methods. Run `python -B switches.py --final` to rebuild its tables and `python -B example_routes.py` to replay the ten maps in the isolated evaluator with no new model requests. The portable verifier checks the winners and reconstructs route lengths from the exported decisions. In switch_routes.csv a zero between customers means the van returned to the depot.

The [screening experiment](screen.md) takes the budget question back into feedback-driven evolution. Three candidates tested twice and four candidates followed by two rechecks both take six opportunities per generation. Only twice-tested candidates can survive. The second policy uses five extra skill-writing calls over five generations. It was proposed after seeing an exploratory comparison using an independent proposal sequence. Its results are secondary. The script `python -B screen_runner.py report` reconstructs each proposal, evaluation, shortlist and exported trio, then verifies the pre-write policy and costs against the saved requests.

For the two new SkillOpt arms, `python -B gate_check.py informed` and `python -B gate_check.py native` verify which updates the trainer actually kept. A slow-update console message places a candidate's hard rate beside the current soft score. They are on different scales. Use the saved decision records instead. Each candidate's soft score is (100 + mean selection score) / 10,000, so it gives the original score ordering. The diagnostic checks every decision whose absolute difference exceeds 0.0000001 points against the original means. It also checks the retained text and both metrics against the individual scores.

The last two columns on page 6 compare the saved code to fresh Python written from the same texts, on the very same 36 selection cases. Both are real measurements. Run `python -B rewrite_gap.py confirm` for the six new seeds, or use `dev` for the pilots. This is an exploratory diagnostic added during confirmation to clarify what an upward curve measures. No more programs are generated. For each skill and family retain the original number of implementations in both conditions, two for Skill-S and one for SkillOpt. Average over every equally likely choice from the three available fresh draws for each slot. The tables also give the comparison using one implementation in every arm. Selection favored the saved programs, so changes are not attributable exclusively to prompt adherence or implementation noise.

The development and confirmation panels are different. Within a panel every method and training seed gets the same instances. The articles "new" and "fresh" mean a new panel or implementation, not fresh data for each training seed. Three variations of a program for the same text are not three training runs. Each exported trio gets three independent searches per document and per family. Each search writes two drafts, selects by fewest failures and then design score, and keeps one program for all cases. The 120 fresh instances never determine any proposal, survival decision or choice of draft.

The diagnostic summary files appear only as the relevant stages finish. Rows labeled start use three independent copies of the same text. The row set is the original Skill-S. Informed is the main new SkillOpt comparator. In postopt we separately reselect from the informed SkillOpt archive. That is a control on the selection rule. The same and top rows respectively repeat a single training-selected text and take three individually strong candidates from the chosen modification. Match uses the same pool as top but selects for joint performance.

- In tables/dev_summary.csv and tables/confirm_summary.csv, each method is one row. In tables/*_seeds.csv the unit is one paired training seed. The family and case tables separate the results by problem and instance. All are generated by [scoring.py](scoring.py).
- Set is a per-instance oracle after averaging implementations. Fixed is a retrospective per-family best single slot. Gain is Set minus Fixed, in score points. All three can be positive for repeated identical text. Scores use 100 × (reference cost / achieved cost − 1), with −100 for invalid results.
- held_gain picks on two implementation draws per instance and measures the difference on the third, averaged over three rotations. It uses two outcomes for each test instance. It does not choose blind. one_family and one_near fix the choice before writing new code. Those two policies use one training implementation per skill. all_family and all_near use all available training implementations. See [blind.py](blind.py).
- guard_* replaces a program with the reference if there is a design failure or its average design score is below zero. These additional scores do not replace the unguarded results.
- In tables/*_pairs.csv, differences are first minus second. The intervals use the paired t statistic across training seeds conditional on shared instances. The unadjusted sign-flip fraction is descriptive. It assumes signs can be exchanged under the null. None of the additional controls changes the primary comparison.
- *physical.csv counts distinct new metered calls. *coverage.csv charges exact cache matches to each method for cost comparisons. *trajectory.csv summarizes the current selection result along each search. These are checked by [audit_follow.py](audit_follow.py). The tally deliberately excludes network attempts with no metered response.
- The [strict-wins diagnostic](pattern.py) checks whether two slots win on different inputs within the same problem. A strict win requires the lowest of a slot's three scores to exceed all six other scores, with no failures among the nine. Blocks are training seed × problem. This is stricter than matching the same implementation index across skills. The variation and covariance columns apply only to blocks with at least two fully valid cases and remove differences in average case difficulty and average skill strength within each draw.
- The separate rule and scheduling probes use [probe.py](probe.py). Their comparisons and request checks are in [probe_summary.py](probe_summary.py). [tasks.py](tasks.py) and [public_packing.py](public_packing.py) use fixed heuristics only, without model calls.

## Recompute local summaries once raw runs are complete

The [screening runner](screen_runner.py) keeps the sealed trainer and its call accounting. The first attempt required the repeat number to be unique across all test documents, which conflicts with shared test seeds. The runner keeps every training ordinal unique and checks a separate set of draw numbers per document against the frozen test plan. It still rejects duplicate calls for the same text and repeat. A shared ledger must include all 54 logical test requests, no more and no fewer. Saved training and completed readouts are reused. Use `python -B screen_runner.py report` for the final audit and `python -B format_check.py --final` for the duplicate-text sensitivity analysis.

For the SkillOpt context comparison use `python -B context_results.py --final`. The original worker `context_check.py` is held fixed by a file hash. Its reporting function hashed the saved filename including `.json`, while the trainer hashes the request tag before creating a filename. The standalone [analysis](context_results.py) uses the original request tag, restores the actual clarified task descriptions for checking messages, and verifies the signatures, inputs and seeds of both optimizer arms. The comparison shares training seeds and the programming seed schedule. Optimizer calls use content-related tags, so only matching requests receive the same per-call seed once the trajectories diverge. Counts are in `tables/context_inputs.csv`. This audit fix changes no model request or score.

Run `python -B precheck.py --final` for the extra one-program deployment check. The saved pre-write policy chooses a skill before new code is written. When the chosen program fails any design case or scores below zero on average on the 28 design cases, use the reference algorithm for that problem. We combine the existing reference fallback and pre-write policy as an exploratory analysis, with the same rule for all methods. No failed program is removed from the original result.

Use the project virtual environment with Python assertions enabled. The local workflow below requires the sibling A/B/C folder and its original private trial records. It does not contact the provider.

    python -B scoring.py dev
    python -B audit_follow.py dev --final
    python -B pattern.py dev
    python -B scoring.py confirm
    python -B audit_follow.py confirm --final
    python -B pattern.py confirm

Use the existing locked choice. Do not change a decision based on confirmation results. Training scripts require the original authorized model gateway and are not invoked by these commands. A local file named STOP in this folder requests a pause before new work. The storage floor is 40.25 GiB. The experiment writer and the rendered reports are separate so that wording can be revised without altering evidence.

### Additional controls

[Budget allocation](allocation.md) compares trying different proposals against evaluating fewer proposals twice. It uses archived independent proposal streams and a fourth separate TSP/CVRP/packing panel. A leakage test replaces every unavailable implementation result with a missing value before selecting again. The chosen portfolios remain the same. The [allocation script](allocation.py) locks the test inputs in advance, and a separate report command recomputes all choices. [Context sensitivity](context_check.py) separately keeps the original SkillOpt optimizer prompt on the new training seeds. Its coding agent has the same clarified interface as every confirmation arm. Matching the optimizer stages only ensures a common requested seed when the native request key before augmentation matches.

## Costs at use time

The separate receipt check uses `python3 -B meter.py` for completed subsets or `python3 -B meter.py --final` for the full audit. It reconciles local success receipts with the supplementary tables and checks that every retried request ultimately has one response. Disconnects have no token receipts. The tables describe recorded usage. A provider invoice would be needed to establish billing.

[Deployment check](deployment.md) separates choosing one skill before programming, choosing one of three programs using the 12 selection instances and running all three on a route. The choice for online bin packing never uses future items. Run `python -B deployment.py` after confirmation. The `use_*.csv` results are secondary diagnostics and the scores of each of the 27 combinations are averaged inside the seed. This check uses existing outputs and makes no new calls.

## Independent panel over the common token range

The [token-window study](token-window.md) reuses training checkpoints with new program generation. The six seeds and all text assignments are bound by the local [manifest](token-window/manifest.json) before readout. Run `python -B token_results.py --final` for the offline accounting and recomputation. The prefix summaries track which states a method exported, the cap interval is shared by all seeds, and a paid API request is charged once per distinct response. The mean result integrates over the exact step function, with one paired value per seed.

[Compact evidence](../../../../output/Skill-S-evidence.zip) is generated by `bundle.py` and includes a standalone, standard-library check of the downstream arithmetic for the principal experiments. Raw prompts, model responses and generated code are excluded.

## Do different implementations preserve the same decisions?

[Behavior comparison](behavior.md) asks each program for an action on precisely the same states. The [offline replay](behavior.py) runs in the project’s isolated worker. It uses saved source and the original task interfaces. A separate check on the host verifies that the actions are legal. Higher excess means more decision differences when changing slots than when drawing another implementation from one slot. The status of failed probes and the limits on the excess agreement are included in tables/behavior_confirm_summary.csv. This diagnostic cannot establish whether a particular action improves the final score.

## How much Gain survives losing the labels?

[Regrouping](regroup.md) keeps all nine saved implementations and tries all 36 ways of regrouping draws into a trio. The method is compared with the mean of these arrangements. Run `python -B regroup.py abc` or `python -B regroup.py confirm` from the project environment. The difference between actual and arbitrary Gain helps measure how much of the observed benefit is specific to the grouping. The [source](regroup.py) checks every arrangement against the independent score implementation on synthetic data. Differences are measured on each of six seeds. The 36 groupings do not act as 36 training repetitions.

## Longer packing streams

[The packing transfer protocol](packing-transfer.md) evaluates the same confirmation programs at three lengths on each of 60 nested streams. The programs never receive future items. The [offline scorer](packtransfer.py) replays every decision and distinguishes changes to placements from changes in the number of bins used. Results include the score for choosing a document before code generation. The observed final hindsight maximum is only a diagnostic in an online problem.

## Could the hint or independent proposals be enough?

The [extra controls](independent.md) preserve the same proposal interface, optional design hint, data and survivor rule. One arm always writes a new document from S0 without seeing any feedback. The other does no training and uses the starting text with the optional suggestion directly. [Verification](independent.py) checks the actual prompts, seed matching, all 36 evaluations and the final decisions from the same selection procedure. Use `python -B independent.py report` for the offline audit after these checks are complete.

## Did a proposal really change its parent?

Run `python -B proposal_replay.py dev` or `python -B proposal_replay.py confirm`. This [offline check](proposal_replay.py) reconstructs all Skill-S prompts from their earlier training states. It injects the archived response without contacting the model. It verifies the proposed text, parent IDs, operator, nominal settings and survival decisions, and flags proposals that repeat a parent or hit the output length limit. Survival counts are descriptive. Which operator was called and which candidates it saw both depend on the generation.

## What if we give the agent two more drafts?

A/B/C kept the length of a search at two drafts. The [paired depth study](depth.md) keeps training depth separate from test depth. For example, the row 4-18-2 uses four drafts during each training search, 18 evaluation opportunities, and two drafts per test search. It uses the same number of training code drafts as 2-36-2. It has fewer generations, a different number of skill-writing requests and potentially a different token cost. The [audit](depth_results.py) checks every prefix, skill proposal, chosen program, test and metered response before calculating paired effects. Run `python -B depth_results.py --final` to rebuild the tables from complete local records. This comparison changes the depth only in Skill-S, so it cannot support a matched-budget comparison to SkillOpt.

## Does one slot per named type explain all the Gain?

[The type analysis](sensitivity.md) considers a stronger comparator. Each of the 12 size and distribution groups can have its own best slot. Set minus this Grouped score is the remaining difference within types. We also measure that difference when the choice is evaluated by a fresh implementation. Use `python -B sensitivity_check.py abc` or `python -B sensitivity_check.py confirm` to recompute. The launcher loads the local regrouping module before paths from the A/B/C project are registered. The independent verifier also recomputes this analysis from archived numbers. Test variation from resampling cases and training seeds appears in the paired tables. All checks stay separate from training and selection.

## Is H2 useful at test time?

Keep the final skills fixed and [replay the first draft](first-draft.md) before any revision. The original H2 result already retains the best by design performance. At each budget, compare these retained programs on the same new 120 cases, including failures. Only the selected version of Skill-S has the additional H4 contrast. This uses the existing isolated program runner and needs no fresh model calls.

## How stable was SkillOpt in the earlier experiments?

[The six-seed chart](../../../../output/SkillOpt-seed-stability.png) uses the earlier three detailed starters and the simple S0 from A/B/C. [The values](tables/skillopt_stability.csv) come from the archived per-seed exports and matched implementation check. A point in the first panel uses all three new implementations per slot. The second panel compares the retained implementation against the average over all 27 ways to pick one fresh implementation for each slot. Both sides solve exactly the same 36 selection cases. In the second panel the saved programs were used during selection, so their advantage over fresh implementations can reflect that selection process. There are six training seeds in each row. The 27 combinations are not new seeds.

## Did a clearer prompt really reduce SkillOpt variation?

[The repeated coding comparison](rewrite-check.md) alternates the order of both prompts while holding six already trained SkillOpt sets fixed. All programs are written afresh under a new request seed shared within each pair. The [verifier](rewrite_check.py) checks the complete request, both draft choices, the winning program and the stored run counts. Two sets of rewrites cannot fully separate changes caused by the provider, training and random code generation.

## Which program could the writer see?

[The donor audit](audit_donors.py) reconstructs the live and historical candidates at each step. It independently checks the eight design cases, donor slot, weaker draw, and exact excerpt supplied to the writer. It never uses final test data. Seeing the excerpt is different from using it. The development reads covered all 51 Transfer proposals, 16 of which showed code from a candidate outside the current set. Only one of those 16 entered a retained set and none of those proposals was still in the last set. This result is descriptive, since later proposals face a different competition and can draw on a larger history.

### Verification of the supplementary comparisons

The [independent control](independent.md) keeps the same complementary selection while removing previous skills, feedback and code excerpts from the proposal writer. [Its additional diagnostics](proposal_diagnostics.py) reuse all six completed runs, with no new requests. These checks were added after viewing the outcomes. They apply the same penalty sensitivity, type grouping, arbitrary assignment and leave-one-seed-out checks used for the main methods. The control cannot establish a benefit for any individual operator.

The [portable evidence archive](../../../../output/Skill-S-evidence.zip) can be checked without credentials or the solver. The verifier reconstructs the paired results and tests case-level arithmetic, selection, program identity and decision availability against the exported numerical records. It never runs generated code. The [status file](tables/STATUS.md) separates model runs from the offline checks.

### Rechecking the H2 and H4 results

Run `python -B verify_depth.py --final` to audit the completed study. The retained program was selected using Python's statistics.mean. The original verifier used statistics.fmean, which rounded a training difference of 1.8e−15 to a tie. The separate verifier reconstructs all draft choices with rational sums, then applies the existing analysis to the original records. The experiment manifest, scored outputs and frozen analysis files are unchanged. This is also checked in the numerical archive.

### Local output folders

Run `python3 -B support_dirs.py` once for the supplemental workers. The inherited atomic saver requires its destination folder to exist. The interleaved comparison first stopped after the program generation for two seeds because the cases folders were missing. On resume, those 216 model responses were already saved. The folder helper changes no study code, inputs or model calls. Each condition has a separate receipt ledger and is checked against its own requests.

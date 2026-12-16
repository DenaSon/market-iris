# Strategy lab 01 — evidence from one tested revision

Open the integration job summary or the strategy-lab artifact (lab.md and lab.json) on a run containing all five required research jobs. Targeted, documentation-only and reused runs can lack these inputs. Never fill gaps from another run. Technical integration checks remain independent of strategy returns. A negative research verdict is valid evidence.

## Reading the report

- Each generated-tick row uses three independent evaluation windows. Training, signal-only and short real-mode coverage diagnostics are excluded. Compare strategy and baseline within a row only. Never pool deposits or sum drawdowns. Net per trade is undefined with zero trades.
- Gold is the training-locked selection, including any no-trade decisions. ADX and breakout retain their own frozen verdicts and failed checks. Profit factors from dissimilar accounting conventions are intentionally excluded. The experiments cover different dates, so no ranking across rows is defensible.
- The [M15 paths](MVP-02E-08A-04.md) section compares two exits on identical reconstructed observations. Quote R is normalized by initial risk. The report checks monthly availability, sample counts, paired differences and count-weighted pooling. These are historical observations without order execution.
- Pullback observations, tight-channel continuation and range-edge response retain their separate study decisions. The new prospective 09A window is sealed and never enters Lab 01. No automatic promotion, new trading rules or change to [Phase 02](MVP-02.md).

## Reproduce

Download five artifacts from one full run using their original directory names. Pass the tested checkout SHA from the reports, which can differ from the pull request head.

```sh
gh run download "$RUN_ID" -D lab-input \
  -n mql5-gold-research -n mql5-adx-research -n mql5-breakout-research \
  -n mql5-pullback-research -n mql5-data-audit
python3 -B scripts/ci/strategy_lab.py lab-input --revision "$TESTED_SHA" --out lab-output
```

Use a new output directory. The report records SHA-256 digests of seven inputs. Missing or mixed revisions and inconsistent totals fail the report. An upstream unavailable-data verdict stays inconclusive.

## First replay

[Run 49840505241](https://github.com/DenaSon/market-iris/actions/runs/49840505241) on tested revision 3fb3f31d5307b940613eef965c44f560a418f49a reproduced 133 paired EMA M15 quote observations. Mean barrier return +0.10793 R versus timed +0.01821 R. October had 47/57 paths available, below 85%. November retained 29 pairs, below 30. The sample remains inconclusive. The generated gold selection, ADX and breakout each produced negative net sums. No new prospective data or live fills were used.

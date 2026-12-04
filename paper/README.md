# Research paper

`main.tex` is an Overleaf-compatible LaTeX manuscript for Milestone 9.

## Compile

1. Zip or upload the whole `paper/` directory (it contains `main.tex`, `generated/` and
   `figures/`).
2. In Overleaf choose **pdfLaTeX** and set `main.tex` as the main document.
3. Compile. No bibliography run is needed: references use an inline `thebibliography`
   environment.

The repository does not include a LaTeX engine, so the manuscript has not been compiled
locally. Before submission, check the log for overfull boxes, then inspect Table
cross-references and figure placement in the generated PDF.

## Generated assets

Never edit `generated/` by hand. Rebuild it from the committed experiment results:

```bash
python scripts/render_paper_assets.py
```

The script reads:

| Manuscript asset | Source |
|---|---|
| `generated/main_results.tex` | `research/experiments/results/main_grid/derived/summary.json` |
| `generated/comparisons.tex` | paired comparisons in the same summary |
| `generated/service_results.tex` | `research/experiments/results/service_variability/derived/summary.json` |
| `generated/parameters.tex` | `data/config/facility_catalog.json` |
| `generated/macros.tex` | summaries, experiment config, scenario config and raw seed values |
| `generated/provenance.tex` | git commit, Python version, platform and config hashes |
| `figures/*.png` | byte copies of `research/experiments/results/*/plots/*.png` |

`tests/experiments/test_paper_assets.py` checks that key macros agree with the saved
summaries, that the results table has all 18 cells, and that every input and figure
referenced by `main.tex` exists.

## Scope statement

Every result in the paper is a simulation output from the project's synthetic airport
model. The paper does not report measurements from a real airport, does not claim
statistical significance, and does not claim that the optimiser generalises beyond the
tested scenarios.

# Replication Package: The Climate-Resilience Ledger

Companion code, simulation modeling, and preprints for the manuscript:  
**"The Climate-Resilience Ledger: Reinterpreting the Indus Script as an Ecological Survival Technology"** (Version 2, submitted to the *Journal of Archaeological Science* / *Nature Ecology & Evolution*).

This repository has been expanded to include a complete **statistical power verification suite and Monte Carlo simulation toolkit** to address the sampling imbalances in the Interactive Corpus of Indus Texts (ICIT) and provide a quantitative roadmap for future archaeological excavations.

---

## 1. Repository Structure

| Directory / File | Description |
| :--- | :--- |
| **`manuscript/`** | |
| ├── `zenodo_preprint_v2.pdf` | Academic preprint typeset in LaTeX with advanced statistical expansions. |
| ├── `journal_submission_package.md` | Abstract, cover letter, and peer-review defense guide. |
| ├── `archaeological_excavation_proposal.md` | Targeted field proposal outlining earthwork and ceramic sorting logistics. |
| **`analysis/`** | |
| ├── `analyze_icit.py` | Original script to parse ICIT SQL mirror, classify settlements, and run Fisher's exact tests. |
| ├── `ledger_power_simulator.py` | **[NEW]** Interactive Monte Carlo simulator for statistical power sweeps. |
| **`results/`** | |
| ├── `simulated_power_frontiers.png` | Plot charting simulated statistical power vs. peripheral sample size. |
| ├── `simulated_archaeological_scenarios.csv` | Grid search dataset mapping 15 distinct sampling tiers. |
| ├── `frequency_results.csv` | Point estimates and counts for the three "Jar + Numeral" variants. |
| ├── `fisher_tests.csv` | 2x2 contingency tables and exact p-values. |
| ├── `requirements.txt` | Python dependencies. |

---

## 2. Advanced Statistical Power Simulation Tool

Because the peripheral sample size in the ICIT is highly constrained ($n_P = 210$, representing only 8.4% of the corpus), asymptotic approximations are unreliable and conventional tests are severely underpowered. 

`ledger_power_simulator.py` uses high-fidelity **Monte Carlo simulations** to generate virtual corpora and compute exact empirical statistical power ($1 - eta$) and Type II error rates ($eta$). It bypasses the "zero-cell" division issues of standard Wald approximations.

### Features
* **Point Simulation Mode:** Simulates a single configuration of urban and peripheral sample sizes for $N$ trials.
* **Grid Sweep Mode:** Evaluates statistical power across a spectrum of peripheral sample sizes, writing a CSV results table and a publication-quality chart.

---

## 3. Quickstart & Setup

### Setup the Environment
Requires Python 3.9+ with virtual environment recommended:
```bash
# Clone and enter the repository
git clone https://github.com/your-username/climate-resilience-ledger.git
cd climate-resilience-ledger

# Set up virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Run the Point Power Simulator
Estimate the true power of the current sample size (1,000 Monte Carlo runs):
```bash
python analysis/ledger_power_simulator.py simulate --variant co_occurrence --simulations 1000
```

### Execute a Sampling Sweep (Grid Search)
Model power curves from $n_P = 100$ to $n_P = 3,000$ to locate the 80% power frontier:
```bash
python analysis/ledger_power_simulator.py grid --variant co_occurrence --simulations 2000 --output_csv results/simulated_archaeological_scenarios.csv --output_png results/simulated_power_frontiers.png
```
*Outputs written to `results/simulated_archaeological_scenarios.csv` and `results/simulated_power_frontiers.png`.*

---

## 4. Empirical Statistical Power Summary

Using 2,000-run Monte Carlo simulations, we mapped the statistical power curves for the three "Jar + Numeral" variants:

* **Canonical (*Jar → Numeral*):** Power is capped at **10.0%** under current sampling parameters due to a narrow proportion difference ($2.04\%$ vs. $1.43\%$) creating a "power ceiling." Resolving this requires an equal scaling of both groups to $n_U = n_P = 7,103$.
* **Co-occurrence:** Power is currently **15.8%** with an **84.2% chance of a Type II error (false negative)**. The simulation establishes that **$n_P = 1,757$ peripheral inscriptions** are required to cross the standard 80% power frontier.
* **Strict Terminal (*Numeral → Jar*):** Currently has a power of **29.4%**. The 80% power frontier is reached at **$n_P = 1,119$ peripheral inscriptions**.

---

## 5. Dependencies (`requirements.txt`)
Ensure these packages are updated in your environment:
```text
matplotlib>=3.7
seaborn>=0.12
numpy>=1.23
scipy>=1.10
pandas>=1.5
```

---

## 6. Citation & Data Attribution
Please cite the companion preprint when utilizing these scripts or models:
```text
Sharma, H. (2026). The Climate-Resilience Ledger: Reinterpreting the Indus Script as an Ecological Survival Technology (Version 2). Zenodo Preprint. https://doi.org/10.5281/zenodo.22649425
```

---
## 7. VFX Forge — AI-Agent VFX Toolkit

`vfx_forge/` is a self-contained visual-effects toolkit designed to be operated by AI agents. It ships three backends (procedural shader scenes, motion graphics as Lottie/SVG/HTML, and video post-effects), an agent-facing CLI whose every command emits a JSON envelope, and an MCP server (`python -m vfx_forge.cli serve`) so MCP-capable agents can call it directly as tools. All effects are seeded and deterministic; parameters are discoverable via `vfx list` / `vfx info` / `vfx schema`.

```bash
python -m vfx_forge.cli shader --effect fire --width 480 --height 480 --frames 24 --fps 12 --seed 7 --supersample 2 --out fire.gif
python -m vfx_forge.cli motion --effect typewriter --text "Hello, World!" --format lottie --out intro.json
python -m vfx_forge.cli video --input fire.gif --effect vhs --strength 1.2 --out fire_vhs.gif
```

Renderer quality: 2x supersampling (`--supersample 2`), seeded anti-banding dither, and a one-call finishing pass (`video_fx.finish`) that composes post effect + color grade + film grain + vignette.

Dependencies and full agent integration guide: [`vfx_forge/README.md`](vfx_forge/README.md). Tests: `python -m unittest tests.test_vfx_forge`.

---
## 8. AI Production Studio — 50 AI agents running the whole show

`studio/` turns the toolkit into a full virtual production studio: a roster of **50 AI agents** across six departments (Executive, Story & Design, 3D, VFX, Editorial & Post, Technical Operations), an agent-only **Blender bridge** (deterministic headless `bpy` scripts, executed automatically when Blender is installed), an agent-only **DaVinci Resolve bridge** (EDL timelines, grade recipes, render presets), and a pipeline that decomposes any brief into tasks and assigns them to qualified agents. One MCP server (`python -m studio.cli serve`) exposes the entire studio plus all VFX Forge tools — 11 tools over a single connection.

```bash
python -m studio.cli roster --summary
python -m studio.cli run --brief "A lighthouse keeper discovers an ocean of stars" --shots 4 --seed 7
python -m studio.cli run --brief "A dragon awakens beneath a burning city" --shots 6 --seed 42 --quality best
```

Productions run through a 9-beat narrative structure (varied effects per shot, keyword-matched hero effect) and a `--quality` dial (`draft`/`good`/`best`) that controls supersampling and frame counts. Every plate receives a finishing pass (grade + grain + vignette) and QC measures luma statistics per shot. When ffmpeg is available, the pipeline also assembles a talking `10_deliver/master.mp4`: espeak-ng narration, procedural score and SFX, burned-in kinetic captions and scene art, ping-pong 24fps motion, and a CTA end card — gated by QC.

See [`studio/README.md`](studio/README.md). Tests: `python -m unittest tests.test_studio tests.test_vfx_forge`.

---
**Contact:** Harshit Sharma — harshit28102@gmail.com

# bisimulation-findings

Relational, category-theoretic, and coalgebraic state-space analysis for chess openings and endgames—combining bisimulation partition refinement, Lawvere movement-hop metrics, presheaf/sheaf gluing obstructions, Heyting subobject motif predicates, and an interactive local board overlay.

## Core Concepts

* **Endgame Fibrations & Bisimulation Collapse:** Decomposes pawn-bearing endgames into monotone pawn-skeleton bases with piece-and-king fibers, compressing state spaces via Paige–Tarjan partition refinement and retrograde controllable preimages ($\text{CPre}$) without heterogeneous split buckets.
* **Intrinsic Lawvere "Suck" & Terrain Resistance (`scripts/intrinsic_momentum.py`):** Measures piece movement-hop distances ($d_{\text{move}}$) through occupancy and ray occlusions toward central and enemy-king targets (`d4`, `e4`, `d5`, `e5`, `ek`). Replaces hardcoded development heuristics with an intrinsic metric gradient (`intrinsic_suck`, `terrain_resistance`, `blocked_sliders`, `open_ray_reach`).
* **Topos Presheaves, Heyting Motifs & Compositional State Terms (`scripts/topos_opening.py`):**
  * **Presheaf Regions:** Restricts occupancy, attack sets, and enemy-king Chebyshev distances onto overlapping board regions (`CENTER_CORE`, `EK_RING_AND_CONE`, `FLANK_AND_DEVELOPMENT`, `GLOBAL_BOARD`) to measure local-to-global gluing obstructions.
  * **Precedence-Ranked Motif Hierarchy:** Evaluates human-interpretable motifs (`KING_RING_PINCH` > `RAY_PIN_OR_SKEWER` > `CENTER_FORK_OR_DISCOVERY` > `CENTRAL_TENSION_LOCK` > `DEVELOPMENT_MOMENTUM`) as Heyting subobject predicates and tracks borderline margins where competing motifs nearly tie.
  * **Compositional State-Term Passing:** Logs `passed` ($\text{Terms}_{t-1} \cap \text{Terms}_t$), `+introduced` ($\text{Terms}_t \setminus \text{Terms}_{t-1}$), and `-dropped` ($\text{Terms}_{t-1} \setminus \text{Terms}_t$) structural predicates across plies.
* **Local Geometric Board Overlay (`scripts/board_overlay_server.py`):** Serves a local SVG chessboard overlay (`http://127.0.0.1:8765`) displaying presheaf bounding hulls, enemy-king ring/cone geometry, directed piece attack/protection vectors, motif borderlines, and live Lawvere suck deltas as you step through lines or click legal moves.

## Repository Structure

```text
bisimulation-findings/
├── scripts/
│   ├── intrinsic_momentum.py     # Lawvere terrain-weighted hop distances & intrinsic suck
│   ├── topos_opening.py          # Presheaf sections, Heyting motifs, borderlines & ply traces
│   └── board_overlay_server.py   # Local HTTP/SVG geometric board overlay UI
└── README.md
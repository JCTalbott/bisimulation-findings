from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple
import chess


def _chebyshev(a: Optional[chess.Square], b: Optional[chess.Square]) -> int:
    if a is None or b is None:
        return 99
    return max(
        abs(chess.square_file(a) - chess.square_file(b)),
        abs(chess.square_rank(a) - chess.square_rank(b)),
    )


def _manhattan(a: Optional[chess.Square], b: Optional[chess.Square]) -> int:
    if a is None or b is None:
        return 99
    return abs(chess.square_file(a) - chess.square_file(b)) + abs(
        chess.square_rank(a) - chess.square_rank(b)
    )


@dataclass(frozen=True)
class OpeningRegion:
    name: str
    squares: Tuple[chess.Square, ...]

    def restrict_board(self, board: chess.Board) -> Dict[str, object]:
        mover = board.turn
        enemy = not mover
        ek_sq = board.king(enemy)
        ok_sq = board.king(mover)
        occupancy: Dict[str, str] = {}
        mover_attacked: List[str] = []
        enemy_attacked: List[str] = []
        lawvere_hops: Dict[str, int] = {}

        for sq in self.squares:
            sname = chess.square_name(sq)
            piece = board.piece_at(sq)
            if piece is not None:
                side = "W" if piece.color == chess.WHITE else "B"
                occupancy[sname] = f"{side}:{chess.piece_symbol(piece.piece_type)}"
            if board.is_attacked_by(mover, sq):
                mover_attacked.append(sname)
            if board.is_attacked_by(enemy, sq):
                enemy_attacked.append(sname)
            lawvere_hops[sname] = _chebyshev(sq, ek_sq)

        return {
            "region": self.name,
            "turn": "W" if mover == chess.WHITE else "B",
            "occupancy": tuple(sorted(occupancy.items())),
            "mover_attacked": tuple(sorted(mover_attacked)),
            "enemy_attacked": tuple(sorted(enemy_attacked)),
            "ek_chebyshev": tuple(sorted(lawvere_hops.items())),
            "ok_chebyshev_to_ek": _chebyshev(ok_sq, ek_sq),
        }


OPENING_REGIONS: Tuple[OpeningRegion, ...] = (
    OpeningRegion(
        name="CENTER_CORE",
        squares=(chess.D4, chess.E4, chess.D5, chess.E5, chess.C4, chess.F4, chess.C5, chess.F5),
    ),
    OpeningRegion(
        name="EK_RING_AND_CONE",
        squares=(
            chess.A8, chess.B8, chess.C8, chess.D8, chess.E8, chess.F8, chess.G8, chess.H8,
            chess.A7, chess.B7, chess.C7, chess.D7, chess.E7, chess.F7, chess.G7, chess.H7,
            chess.D6, chess.E6, chess.F6,
        ),
    ),
    OpeningRegion(
        name="FLANK_AND_DEVELOPMENT",
        squares=(
            chess.B1, chess.C1, chess.F1, chess.G1, chess.A2, chess.B2, chess.G2, chess.H2,
            chess.B8, chess.C8, chess.F8, chess.G8, chess.A7, chess.B7, chess.G7, chess.H7,
        ),
    ),
    OpeningRegion(
        name="GLOBAL_BOARD",
        squares=tuple(chess.SQUARES),
    ),
)


@dataclass(frozen=True)
class MotifSpec:
    name: str
    priority: int
    description: str
    state_terms: Tuple[str, ...]
    truth_predicate: Callable[[Set[str]], bool]


def _all_present(required: Tuple[str, ...]) -> Callable[[Set[str]], bool]:
    req = set(required)
    return lambda terms: req.issubset(terms)


def _any_present(candidates: Tuple[str, ...]) -> Callable[[Set[str]], bool]:
    cand = set(candidates)
    return lambda terms: len(terms & cand) > 0


MOTIF_HIERARCHY: Tuple[MotifSpec, ...] = (
    MotifSpec(
        name="KING_RING_PINCH",
        priority=1,
        description="Enemy king ring flight squares are starved or contested by converging attackers",
        state_terms=("ek_ring_starved", "multi_ray_converge"),
        truth_predicate=_all_present(("ek_ring_starved", "multi_ray_converge")),
    ),
    MotifSpec(
        name="RAY_PIN_OR_SKEWER",
        priority=2,
        description="Sliding ray pins or skewers an enemy piece or aligns along king/ray lines",
        state_terms=("ray_aligned", "occluder_pinned", "line_sever_threat"),
        truth_predicate=_any_present(("occluder_pinned", "line_sever_threat")),
    ),
    MotifSpec(
        name="CENTER_FORK_OR_DISCOVERY",
        priority=3,
        description="Piece occupies a multi-target hub or opens a discovered attack ray",
        state_terms=("hub_multi_target", "discovered_ray_open"),
        truth_predicate=_any_present(("hub_multi_target", "discovered_ray_open")),
    ),
    MotifSpec(
        name="CENTRAL_TENSION_LOCK",
        priority=4,
        description="Opposing central pawns or minor pieces lock tension on d4/e4/d5/e5",
        state_terms=("center_tension", "pawn_chain_link"),
        truth_predicate=_any_present(("center_tension", "pawn_chain_link")),
    ),
    MotifSpec(
        name="DEVELOPMENT_MOMENTUM",
        priority=5,
        description="Minor piece development or king safety shifts tempo and connectivity",
        state_terms=("tempo_advance", "king_safety_shift"),
        truth_predicate=_any_present(("tempo_advance", "king_safety_shift")),
    ),
)


@dataclass
class ToposPositionState:
    fen: str
    turn: str
    terms: Set[str]
    presheaf_sections: Dict[str, Dict[str, object]]
    sheaf_gluing_obstruction: float
    subobject_truth: Dict[str, bool]
    active_motifs: List[str]
    borderline_motifs: List[Tuple[str, str, float]]
    piece_edges: List[Tuple[str, str, str]]
    edge_metrics: Dict[str, float]


def _king_ring(board: chess.Board, color: chess.Color) -> chess.SquareSet:
    ksq = board.king(color)
    if ksq is None:
        return chess.SquareSet()
    return chess.SquareSet(chess.BB_KING_ATTACKS[ksq])


def compute_topos_state(board: chess.Board) -> ToposPositionState:
    mover = board.turn
    enemy = not mover
    ek_sq = board.king(enemy)
    ok_sq = board.king(mover)

    ring = _king_ring(board, enemy)
    unattacked_ring = [s for s in ring if not board.is_attacked_by(mover, s)]
    ring_attackers = chess.SquareSet()
    for s in ring:
        ring_attackers |= board.attackers(mover, s)

    center_sqs = [chess.D4, chess.E4, chess.D5, chess.E5]
    center_control = sum(1 for s in center_sqs if board.is_attacked_by(mover, s))
    center_pawns = sum(
        1 for s in center_sqs if board.piece_at(s) and board.piece_at(s).piece_type == chess.PAWN
    )

    pawn_links = 0
    for sq, piece in board.piece_map().items():
        if piece.piece_type == chess.PAWN:
            for tgt in board.attacks(sq):
                other = board.piece_at(tgt)
                if other is not None and other.piece_type == chess.PAWN and other.color == piece.color:
                    pawn_links += 1

    pins_found = sum(
        1 for sq, piece in board.piece_map().items() if piece.color == enemy and board.is_pinned(enemy, sq)
    )

    fork_nodes = 0
    discovered_open = 0
    for sq, piece in board.piece_map().items():
        if piece.color == mover and piece.piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
            targets = board.attacks(sq) & board.occupied_co[enemy]
            if len(targets) >= 2:
                fork_nodes += 1
        if piece.color == mover and piece.piece_type in (chess.BISHOP, chess.ROOK, chess.QUEEN):
            for tgt in board.attacks(sq):
                if tgt == ek_sq or (board.piece_at(tgt) and board.piece_at(tgt).color == enemy):
                    discovered_open += 1

    start_minors = {
        chess.WHITE: {chess.B1, chess.G1, chess.C1, chess.F1},
        chess.BLACK: {chess.B8, chess.G8, chess.C8, chess.F8},
    }[mover]
    developed_minors = sum(
        1 for sq in start_minors if board.piece_at(sq) is None or board.piece_at(sq).color != mover
    )

    terms: Set[str] = set()
    if len(unattacked_ring) <= 1 and len(ring_attackers) >= 2:
        terms.update(("ek_ring_starved", "multi_ray_converge"))
    if pins_found > 0:
        terms.update(("ray_aligned", "occluder_pinned", "line_sever_threat"))
    if fork_nodes > 0:
        terms.add("hub_multi_target")
    if discovered_open >= 2:
        terms.add("discovered_ray_open")
    if center_pawns >= 2 or center_control >= 3:
        terms.add("center_tension")
    if pawn_links >= 2:
        terms.add("pawn_chain_link")
    if developed_minors >= 2:
        terms.add("tempo_advance")
    if ok_sq is not None and chess.square_file(ok_sq) in (1, 2, 6):
        terms.add("king_safety_shift")

    sections = {reg.name: reg.restrict_board(board) for reg in OPENING_REGIONS}
    center_occ = dict(sections["CENTER_CORE"]["occupancy"])
    global_occ = dict(sections["GLOBAL_BOARD"]["occupancy"])
    mismatches = sum(1 for k, v in center_occ.items() if global_occ.get(k) != v)
    obstruction = round(mismatches / max(1, len(center_occ) + len(global_occ)), 4)

    subobject_truth = {spec.name: spec.truth_predicate(terms) for spec in MOTIF_HIERARCHY}

    scored_motifs: List[Tuple[str, int, float]] = []
    for spec in MOTIF_HIERARCHY:
        overlap = len(terms & set(spec.state_terms)) / max(1, len(spec.state_terms))
        scored_motifs.append((spec.name, spec.priority, round(overlap, 3)))

    active_motifs = [name for name, _, score in scored_motifs if score >= 0.5]
    if not active_motifs:
        active_motifs = ["DEVELOPMENT_MOMENTUM"]

    borderline_motifs: List[Tuple[str, str, float]] = []
    for i in range(len(scored_motifs)):
        for j in range(i + 1, len(scored_motifs)):
            n1, _, s1 = scored_motifs[i]
            n2, _, s2 = scored_motifs[j]
            margin = abs(s1 - s2)
            if margin <= 0.34 and (s1 > 0.0 or s2 > 0.0):
                borderline_motifs.append((n1, n2, round(1.0 - margin, 3)))

    piece_edges: List[Tuple[str, str, str]] = []
    for src_sq, src_piece in board.piece_map().items():
        for dst_sq in board.attacks(src_sq):
            dst_piece = board.piece_at(dst_sq)
            if dst_piece is not None:
                rel = "protects" if dst_piece.color == src_piece.color else "attacks"
                piece_edges.append((
                    f"{chess.piece_symbol(src_piece.piece_type)}{chess.square_name(src_sq)}",
                    f"{chess.piece_symbol(dst_piece.piece_type)}{chess.square_name(dst_sq)}",
                    rel,
                ))

    edge_metrics = {
        "legal_moves": float(board.legal_moves.count()),
        "unattacked_ek_ring": float(len(unattacked_ring)),
        "pinned_enemy_pieces": float(pins_found),
        "fork_hubs": float(fork_nodes),
        "center_control": float(center_control),
        "connectivity_edges": float(len(piece_edges)),
        "ek_cheb_dist_to_ok": float(_chebyshev(ek_sq, ok_sq)),
        "ek_manh_dist_to_ok": float(_manhattan(ek_sq, ok_sq)),
        "sheaf_gluing_obstruction": obstruction,
    }

    return ToposPositionState(
        fen=board.fen(),
        turn="white" if mover == chess.WHITE else "black",
        terms=terms,
        presheaf_sections=sections,
        sheaf_gluing_obstruction=obstruction,
        subobject_truth=subobject_truth,
        active_motifs=active_motifs,
        borderline_motifs=borderline_motifs,
        piece_edges=piece_edges,
        edge_metrics=edge_metrics,
    )

def implies(p: bool, q: bool) -> bool:
    return (not p) or q


def heyting_conjunction(p: bool, q: bool) -> bool:
    return p and q


def heyting_disjunction(p: bool, q: bool) -> bool:
    return p or q


def heyting_implication(p: bool, q: bool) -> bool:
    return implies(p, q)


def heyting_negation(p: bool) -> bool:
    return not p


def trace_topos_opening(uci_moves: Iterable[str]) -> List[Dict[str, object]]:
    board = chess.Board()
    prev = compute_topos_state(board)
    log: List[Dict[str, object]] = []

    for ply, uci in enumerate(uci_moves, start=1):
        move = chess.Move.from_uci(uci)
        san = board.san(move)
        board.push(move)
        curr = compute_topos_state(board)

        passed = sorted(prev.terms & curr.terms)
        introduced = sorted(curr.terms - prev.terms)
        dropped = sorted(prev.terms - curr.terms)

        pin_truth = curr.subobject_truth["RAY_PIN_OR_SKEWER"]
        center_truth = curr.subobject_truth["CENTRAL_TENSION_LOCK"]
        lawvere_implies_pin = heyting_implication(
            curr.edge_metrics["ek_cheb_dist_to_ok"] <= 6.0, pin_truth
        )

        log.append({
            "ply": ply,
            "move_san": san,
            "active_motifs": curr.active_motifs,
            "subobject_truth": curr.subobject_truth,
            "borderline_motifs": curr.borderline_motifs,
            "passed_terms": passed,
            "introduced_terms": introduced,
            "dropped_terms": dropped,
            "sheaf_gluing_obstruction": curr.sheaf_gluing_obstruction,
            "lawvere_implies_pin": lawvere_implies_pin,
            "center_and_pin": heyting_conjunction(center_truth, pin_truth),
            "connectivity_count": len(curr.piece_edges),
        })
        prev = curr

    return log


if __name__ == "__main__":
    sample_line = ["e2e4", "c7c5", "g1f3", "d7d6", "d2d4", "c5d4", "f3d4", "g8f6", "b1c3", "a7a6", "c1g5"]
    for row in trace_topos_opening(sample_line):
        print(
            f"Ply {row['ply']:02d} {row['move_san']:4s} | "
            f"motifs={row['active_motifs']} | "
            f"passed={row['passed_terms']} | "
            f"+{row['introduced_terms']} | "
            f"-{row['dropped_terms']} | "
            f"obs={row['sheaf_gluing_obstruction']}"
        )
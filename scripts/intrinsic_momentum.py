from collections import deque
from typing import Dict, List
import chess


def _step_squares(sq: chess.Square, piece_type: chess.PieceType, side: chess.Color) -> List[chess.Square]:
    if piece_type == chess.KNIGHT:
        return list(chess.SquareSet(chess.BB_KNIGHT_ATTACKS[sq]))
    if piece_type == chess.KING:
        return list(chess.SquareSet(chess.BB_KING_ATTACKS[sq]))
    if piece_type == chess.PAWN:
        step = 8 if side == chess.WHITE else -8
        out: List[chess.Square] = []
        f_sq = sq + step
        if 0 <= f_sq < 64:
            out.append(f_sq)
            start_rank = 1 if side == chess.WHITE else 6
            if chess.square_rank(sq) == start_rank and 0 <= sq + 2 * step < 64:
                out.append(sq + 2 * step)
        for df in (-1, 1):
            nf = chess.square_file(sq) + df
            nr = chess.square_rank(sq) + (1 if side == chess.WHITE else -1)
            if 0 <= nf < 8 and 0 <= nr < 8:
                out.append(chess.square(nf, nr))
        return out
    empty = chess.Board(None)
    empty.set_piece_at(sq, chess.Piece(piece_type, side))
    return list(empty.attacks(sq))


def lawvere_terrain_hop_distance(
    board: chess.Board,
    start_sq: chess.Square,
    goal_sq: chess.Square,
    piece_type: chess.PieceType,
    side: chess.Color,
) -> float:
    if start_sq == goal_sq:
        return 0.0
    best_cost: Dict[chess.Square, float] = {start_sq: 0.0}
    queue = deque([start_sq])
    while queue:
        sq = queue.popleft()
        cur = best_cost[sq]
        for nxt in _step_squares(sq, piece_type, side):
            occ = board.piece_at(nxt)
            if occ is not None and occ.color == side and nxt != goal_sq:
                step_cost = 1.75
            elif occ is not None and occ.color != side and nxt != goal_sq:
                step_cost = 1.35
            else:
                step_cost = 1.0
            cand = cur + step_cost
            if cand < best_cost.get(nxt, 999.0):
                best_cost[nxt] = cand
                queue.append(nxt)
    return best_cost.get(goal_sq, 12.0)


def intrinsic_development_suck(board: chess.Board, side: chess.Color) -> Dict[str, float]:
    enemy = not side
    ek_sq = board.king(enemy)
    targets = [s for s in (chess.D4, chess.E4, chess.D5, chess.E5, ek_sq) if s is not None]
    min_hops: List[float] = []
    blocked_sliders = 0
    open_ray_reach = 0

    for sq, piece in board.piece_map().items():
        if piece.color == side:
            best = min(lawvere_terrain_hop_distance(board, sq, g, piece.piece_type, side) for g in targets)
            min_hops.append(best)
            if piece.piece_type in (chess.BISHOP, chess.ROOK, chess.QUEEN):
                free_att = [
                    t for t in board.attacks(sq)
                    if board.piece_at(t) is None or board.piece_at(t).color != side
                ]
                open_ray_reach += len(free_att)
                if len(free_att) == 0:
                    blocked_sliders += 1

    mean_hop = sum(min_hops) / max(1, len(min_hops))
    terrain_resistance = float(blocked_sliders) + 1.0 / float(1 + open_ray_reach)
    intrinsic_suck = round(1.0 / (1.0 + mean_hop * (1.0 + 0.25 * terrain_resistance)), 4)

    return {
        "mean_target_hops": round(mean_hop, 4),
        "blocked_sliders": float(blocked_sliders),
        "open_ray_reach": float(open_ray_reach),
        "terrain_resistance": round(terrain_resistance, 4),
        "intrinsic_suck": intrinsic_suck,
    }


if __name__ == "__main__":
    base = chess.Board()
    s0 = intrinsic_development_suck(base, chess.WHITE)
    print("s0 (White):", s0)
    for uci in ("e2e4", "d2d4", "g1f3", "c2c4", "a2a3"):
        b = chess.Board()
        b.push_uci(uci)
        st = intrinsic_development_suck(b, chess.WHITE)
        delta = round(st["intrinsic_suck"] - s0["intrinsic_suck"], 4)
        print(f"{uci:4s} -> {st} | delta_suck={delta:+.4f}")
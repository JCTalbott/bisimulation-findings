from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import sys
from urllib.parse import parse_qs, urlparse
import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from intrinsic_momentum import intrinsic_development_suck
from topos_opening import OPENING_REGIONS, compute_topos_state


def build_board_payload(board: chess.Board, history_uci: list[str]) -> dict:
    mover = board.turn
    enemy = not mover
    st = compute_topos_state(board)
    suck_mover = intrinsic_development_suck(board, mover)
    suck_enemy = intrinsic_development_suck(board, enemy)

    prev_terms = set()
    if len(history_uci) > 0:
        prev_b = chess.Board()
        for m in history_uci[:-1]:
            prev_b.push_uci(m)
        prev_terms = compute_topos_state(prev_b).terms

    passed = sorted(prev_terms & st.terms) if history_uci else []
    introduced = sorted(st.terms - prev_terms) if history_uci else sorted(st.terms)
    dropped = sorted(prev_terms - st.terms) if history_uci else []

    pieces = []
    for sq, p in board.piece_map().items():
        pieces.append({
            "sq": chess.square_name(sq),
            "file": chess.square_file(sq),
            "rank": chess.square_rank(sq),
            "color": "white" if p.color == chess.WHITE else "black",
            "symbol": chess.piece_symbol(p.piece_type),
            "unicode": p.unicode_symbol(),
        })

    attack_vectors = []
    for src_sq, src_p in board.piece_map().items():
        for dst_sq in board.attacks(src_sq):
            dst_p = board.piece_at(dst_sq)
            if dst_p is not None:
                attack_vectors.append({
                    "from_sq": chess.square_name(src_sq),
                    "from_f": chess.square_file(src_sq),
                    "from_r": chess.square_rank(src_sq),
                    "to_sq": chess.square_name(dst_sq),
                    "to_f": chess.square_file(dst_sq),
                    "to_r": chess.square_rank(dst_sq),
                    "rel": "protects" if dst_p.color == src_p.color else "attacks",
                    "side": "white" if src_p.color == chess.WHITE else "black",
                })

    regions = []
    for reg in OPENING_REGIONS:
        fs = [chess.square_file(s) for s in reg.squares]
        rs = [chess.square_rank(s) for s in reg.squares]
        regions.append({
            "name": reg.name,
            "min_f": min(fs),
            "max_f": max(fs),
            "min_r": min(rs),
            "max_r": max(rs),
        })

    ek_sq = board.king(enemy)
    ok_sq = board.king(mover)
    legal_moves = [m.uci() for m in board.legal_moves]

    return {
        "fen": board.fen(),
        "turn": "white" if mover == chess.WHITE else "black",
        "ply": len(history_uci),
        "history_uci": history_uci,
        "legal_moves": legal_moves,
        "pieces": pieces,
        "attack_vectors": attack_vectors,
        "regions": regions,
        "ek_sq": chess.square_name(ek_sq) if ek_sq is not None else None,
        "ek_f": chess.square_file(ek_sq) if ek_sq is not None else None,
        "ek_r": chess.square_rank(ek_sq) if ek_sq is not None else None,
        "ok_sq": chess.square_name(ok_sq) if ok_sq is not None else None,
        "active_motifs": st.active_motifs,
        "borderline_motifs": st.borderline_motifs,
        "edge_metrics": st.edge_metrics,
        "passed_terms": passed,
        "introduced_terms": introduced,
        "dropped_terms": dropped,
        "suck_mover": suck_mover,
        "suck_enemy": suck_enemy,
    }


HTML_PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<title>Topos & Motif Board Overlay</title>
<style>
  body { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; background: #111317; color: #e6edf3; margin: 0; display: flex; gap: 20px; padding: 20px; }
  .board-wrap { position: relative; width: 560px; height: 560px; flex: 0 0 560px; }
  svg { width: 560px; height: 560px; display: block; border-radius: 6px; }
  .panel { flex: 1; background: #181c23; border: 1px solid #2b313c; border-radius: 8px; padding: 16px; display: flex; flex-direction: column; gap: 12px; max-height: 92vh; overflow: auto; }
  .controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  button, input { background: #232934; color: #e6edf3; border: 1px solid #3a4252; border-radius: 5px; padding: 6px 10px; font-family: inherit; cursor: pointer; }
  button:hover { background: #2e3645; }
  .tag { display: inline-block; padding: 3px 7px; border-radius: 4px; background: #232c3d; margin: 2px; font-size: 12px; }
  .metric-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; font-size: 12px; }
  .card { background: #12161c; padding: 8px 10px; border-radius: 6px; border: 1px solid #242a35; }
</style>
</head>
<body>
<div class="board-wrap">
  <svg id="board" viewBox="0 0 800 800"></svg>
</div>
<div class="panel">
  <div class="controls">
    <button id="btn-reset">Reset s0</button>
    <button id="btn-undo">Undo Ply</button>
    <label><input type="checkbox" id="chk-regions" checked/> Presheaf Boxes</label>
    <label><input type="checkbox" id="chk-edges" checked/> Piece Vectors</label>
    <label><input type="checkbox" id="chk-ring" checked/> EK Ring</label>
  </div>
  <div class="controls">
    <input id="uci-line" style="flex:1" value="e2e4 c7c5 g1f3 d7d6 d2d4 cxd4 f3d4 g8f6 b1c3 a7a6 c1g5"/>
    <button id="btn-load">Play Line</button>
  </div>
  <div id="status" class="card"></div>
  <div class="card">
    <div><strong>Active Motifs (Precedence Ranked):</strong></div>
    <div id="motifs"></div>
    <div style="margin-top:6px"><strong>Borderlines:</strong> <span id="borderlines"></span></div>
  </div>
  <div class="card">
    <div><strong>Compositional State Terms:</strong></div>
    <div id="terms"></div>
  </div>
  <div class="metric-grid" id="metrics"></div>
</div>
<script>
let stateData = null;
let selectedSq = null;

function sqToXY(f, r) {
  return { x: f * 100 + 50, y: (7 - r) * 100 + 50 };
}

async function fetchState(uciList=[]) {
  const q = encodeURIComponent(uciList.join(","));
  const res = await fetch(`/api/state?moves=${q}`);
  stateData = await res.json();
  selectedSq = null;
  render();
}

function render() {
  const svg = document.getElementById("board");
  svg.innerHTML = "";
  const showReg = document.getElementById("chk-regions").checked;
  const showEdges = document.getElementById("chk-edges").checked;
  const showRing = document.getElementById("chk-ring").checked;

  for (let r = 0; r < 8; r++) {
    for (let f = 0; f < 8; f++) {
      const dark = (f + r) % 2 === 1;
      const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      rect.setAttribute("x", f * 100);
      rect.setAttribute("y", (7 - r) * 100);
      rect.setAttribute("width", 100);
      rect.setAttribute("height", 100);
      rect.setAttribute("fill", dark ? "#2c3545" : "#49566e");
      const sname = "abcdefgh"[f] + (r + 1);
      rect.onclick = () => onSquareClick(sname);
      svg.appendChild(rect);
    }
  }

  if (showReg) {
    const palette = {
      "CENTER_CORE": "#38bdf8",
      "EK_RING_AND_CONE": "#f97316",
      "FLANK_AND_DEVELOPMENT": "#a78bfa",
      "GLOBAL_BOARD": "#22c55e"
    };
    for (const reg of stateData.regions) {
      if (reg.name === "GLOBAL_BOARD") continue;
      const x = reg.min_f * 100;
      const y = (7 - reg.max_r) * 100;
      const w = (reg.max_f - reg.min_f + 1) * 100;
      const h = (reg.max_r - reg.min_r + 1) * 100;
      const box = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      box.setAttribute("x", x + 3);
      box.setAttribute("y", y + 3);
      box.setAttribute("width", w - 6);
      box.setAttribute("height", h - 6);
      box.setAttribute("fill", palette[reg.name] || "#38bdf8");
      box.setAttribute("fill-opacity", "0.08");
      box.setAttribute("stroke", palette[reg.name] || "#38bdf8");
      box.setAttribute("stroke-dasharray", "6,4");
      box.setAttribute("stroke-width", "2");
      box.setAttribute("pointer-events", "none");
      svg.appendChild(box);
    }
  }

  if (showRing && stateData.ek_f !== null) {
    const c = sqToXY(stateData.ek_f, stateData.ek_r);
    const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    circle.setAttribute("cx", c.x);
    circle.setAttribute("cy", c.y);
    circle.setAttribute("r", 135);
    circle.setAttribute("fill", "none");
    circle.setAttribute("stroke", "#fb7185");
    circle.setAttribute("stroke-width", "3");
    circle.setAttribute("stroke-dasharray", "8,5");
    circle.setAttribute("pointer-events", "none");
    svg.appendChild(circle);
  }

  if (showEdges) {
    for (const v of stateData.attack_vectors) {
      const p1 = sqToXY(v.from_f, v.from_r);
      const p2 = sqToXY(v.to_f, v.to_r);
      const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      line.setAttribute("x1", p1.x);
      line.setAttribute("y1", p1.y);
      line.setAttribute("x2", p2.x);
      line.setAttribute("y2", p2.y);
      line.setAttribute("stroke", v.rel === "attacks" ? "#f43f5e" : "#34d399");
      line.setAttribute("stroke-width", v.rel === "attacks" ? "3" : "2");
      line.setAttribute("stroke-opacity", "0.75");
      line.setAttribute("pointer-events", "none");
      svg.appendChild(line);
    }
  }

  if (selectedSq) {
    const targets = stateData.legal_moves.filter(m => m.startsWith(selectedSq)).map(m => m.slice(2, 4));
    for (const t of targets) {
      const f = "abcdefgh".indexOf(t[0]);
      const r = parseInt(t[1], 10) - 1;
      const pt = sqToXY(f, r);
      const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      dot.setAttribute("cx", pt.x);
      dot.setAttribute("cy", pt.y);
      dot.setAttribute("r", 16);
      dot.setAttribute("fill", "#38bdf8");
      dot.setAttribute("fill-opacity", "0.75");
      dot.setAttribute("pointer-events", "none");
      svg.appendChild(dot);
    }
  }

  for (const pc of stateData.pieces) {
    const pt = sqToXY(pc.file, pc.rank);
    const txt = document.createElementNS("http://www.w3.org/2000/svg", "text");
    txt.setAttribute("x", pt.x);
    txt.setAttribute("y", pt.y + 18);
    txt.setAttribute("text-anchor", "middle");
    txt.setAttribute("font-size", "58");
    txt.setAttribute("fill", pc.color === "white" ? "#ffffff" : "#0b0e14");
    txt.setAttribute("stroke", pc.color === "white" ? "#0b0e14" : "#e2e8f0");
    txt.setAttribute("stroke-width", "1.5");
    txt.setAttribute("pointer-events", "none");
    txt.textContent = pc.unicode;
    svg.appendChild(txt);
  }

  document.getElementById("status").innerHTML =
    `<strong>Ply:</strong> ${stateData.ply} | <strong>Turn:</strong> ${stateData.turn} | <strong>FEN:</strong> ${stateData.fen}`;
  document.getElementById("motifs").innerHTML =
    stateData.active_motifs.map(m => `<span class="tag">${m}</span>`).join("");
  document.getElementById("borderlines").textContent = JSON.stringify(stateData.borderline_motifs);
  document.getElementById("terms").innerHTML =
    `<div>Passed: ${stateData.passed_terms.join(", ") || "none"}</div>` +
    `<div>+Introduced: ${stateData.introduced_terms.join(", ") || "none"}</div>` +
    `<div>-Dropped: ${stateData.dropped_terms.join(", ") || "none"}</div>`;
  document.getElementById("metrics").innerHTML = Object.entries({
    ...stateData.edge_metrics,
    mover_suck: stateData.suck_mover.intrinsic_suck,
    enemy_suck: stateData.suck_enemy.intrinsic_suck,
  }).map(([k, v]) => `<div class="card"><strong>${k}:</strong> ${v}</div>`).join("");
}

function onSquareClick(sname) {
  if (!selectedSq) {
    selectedSq = sname;
    render();
    return;
  }
  const cand = selectedSq + sname;
  const match = stateData.legal_moves.find(m => m.startsWith(cand));
  if (match) {
    fetchState([...stateData.history_uci, match]);
  } else {
    selectedSq = sname;
    render();
  }
}

document.getElementById("btn-reset").onclick = () => fetchState([]);
document.getElementById("btn-undo").onclick = () => fetchState(stateData.history_uci.slice(0, -1));
document.getElementById("btn-load").onclick = () => {
  const tokens = document.getElementById("uci-line").value.trim().split(/\\s+/).filter(Boolean);
  fetchState(tokens);
};
for (const id of ["chk-regions", "chk-edges", "chk-ring"]) {
  document.getElementById(id).onchange = render;
}

fetchState([]);
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            raw = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if parsed.path == "/api/state":
            qs = parse_qs(parsed.query)
            raw_moves = qs.get("moves", [""])[0]
            uci_list = [m.strip() for m in raw_moves.split(",") if m.strip()]
            board = chess.Board()
            valid = []
            for u in uci_list:
                try:
                    mv = chess.Move.from_uci(u)
                    if mv in board.legal_moves:
                        board.push(mv)
                        valid.append(u)
                except ValueError:
                    break
            payload = json.dumps(build_board_payload(board, valid)).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, format, *args):
        return


def main() -> None:
    host = "127.0.0.1"
    port = 8765
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Serving local geometric board overlay at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
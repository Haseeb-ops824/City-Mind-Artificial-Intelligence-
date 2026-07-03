"""
build_city.py  –  CityMind Build City orchestrator (auto-pipeline version).
Entry point: run(screen, clock)

Flow:
  1. Setup screen  → ask rows, cols  (ambulances = 3 fixed)
  2. Building phase → run C1‥C5 automatically in sequence, showing progress
  3. Final view     → full city rendered without grid lines
"""

import pygame, sys, os, threading, math, random, time

# Allow running this file directly (python build_city.py) 
if __package__ is None or __package__ == "":
    _pkg_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _pkg_root not in sys.path:
        sys.path.insert(0, _pkg_root)
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from build_city.core.city_grid import CityGrid
    from build_city.core.constants import (
        AMBULANCE_DEPOT, EMPTY, HOSPITAL, INDUSTRIAL, INF,
        POWER_PLANT, RESIDENTIAL, SCHOOL, TYPE_COLORS, TYPE_NAMES, POLICE_STATION
    )
    import build_city.sprites as SPR
    from build_city.ui import (Button, Spinner, draw_panel, draw_text, draw_mario_text, font,
                               PRIMARY, WHITE, BLACK, ACCENT)
    from build_city.algorithms import layout_csp as C1
    from build_city.algorithms import roads_ga as C2
    from build_city.algorithms import ambulance_ga as C3
    from build_city.algorithms import routing_astar as C4
    from build_city.algorithms import crime_ml as C5
else:
    from .core.city_grid import CityGrid
    from .core.constants import (
        AMBULANCE_DEPOT, EMPTY, HOSPITAL, INDUSTRIAL, INF,
        POWER_PLANT, RESIDENTIAL, SCHOOL, TYPE_COLORS, TYPE_NAMES, POLICE_STATION
    )
    from . import sprites as SPR
    from .ui import (Button, Spinner, draw_panel, draw_text, draw_mario_text, font,
                     PRIMARY, WHITE, BLACK, ACCENT)
    from .algorithms import layout_csp as C1
    from .algorithms import roads_ga as C2
    from .algorithms import ambulance_ga as C3
    from .algorithms import routing_astar as C4
    from .algorithms import crime_ml as C5

FPS        = 60
N_AMBULANCES = 3

# Colours 
BG_DARK    = (12, 20, 50)
GRASS_DARK = (34, 85, 34)
GRASS_MID  = (45, 110, 45)
GRASS_LITE = (60, 130, 55)
GRID_COL   = (80, 130, 80)       # green grid lines
ROAD_COL   = (160, 150, 120)
AMB_COL    = (255, 80,  80)
AMB_COLORS = [(60, 180, 255), (255, 60, 255), (80, 255, 80)] # Blue, Magenta, Green
ROUTE_COL  = (200, 80, 220)
RISK_TINTS = [(0,0,0,0),(200,200,0,70),(200,40,40,110)]


# 1. SETUP SCREEN

def setup_screen(screen, clock):
    W, H = screen.get_size()
    rows_sp = Spinner(W//2 - 122, H//2 - 68, "Rows", 12, 5, 30, w=244)
    cols_sp = Spinner(W//2 - 122, H//2 - 8, "Cols", 12, 5, 30, w=244)
    start   = Button((W//2 - 122, H//2 + 52, 244, 44),
                     "Build City →", color=(40,120,60), font_size=20)

    # Pixel-art animated "city" particles for bg
    particles = [{'x': random.randint(0,W), 'y': random.randint(0,H),
                  'r': random.randint(2,5), 'spd': random.uniform(0.3,1.0),
                  'c': random.choice([GRASS_MID, GRASS_LITE, (80,160,80)])}
                 for _ in range(60)]

    while True:
        dt = clock.tick(FPS) / 1000.0
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                return None
            rows_sp.handle(ev)
            cols_sp.handle(ev)
            if start.handle(ev):
                return rows_sp.value, cols_sp.value

        # Animate particles
        for p in particles:
            p['y'] += p['spd']
            if p['y'] > H:
                p['y'] = 0
                p['x'] = random.randint(0, W)

        screen.fill(BG_DARK)
        for p in particles:
            pygame.draw.circle(screen, p['c'], (int(p['x']), int(p['y'])), p['r'])

        # Panel
        panel = pygame.Rect(W//2 - 130, H//2 - 110, 260, 240)
        draw_panel(screen, panel, color=(14, 24, 60, 220), radius=16)
        pygame.draw.rect(screen, PRIMARY, panel, width=2, border_radius=16)

        draw_mario_text(screen, "Built by Bob the Builder", W//2, H//2 - 150,
                  size=17, color=PRIMARY, center=True)
        draw_mario_text(screen, "Protected by Punjab Police", W//2, H//2 - 125,
                  size=17, color=(160,190,255), center=True)

        rows_sp.draw(screen)
        cols_sp.draw(screen)
        start.draw(screen)
        pygame.display.flip()



# 2. GREEN PIXEL TOP-DOWN BACKGROUND

def make_grass_bg(w, h, tile):
    """Return a Surface of green pixel-art grass for the grid area."""
    surf = pygame.Surface((w, h))
    rng  = random.Random(42)          # fixed seed → stable look
    for gy in range(0, h, tile):
        for gx in range(0, w, tile):
            r = rng.randint(-12, 12)
            base = (45 + r, 110 + r//2, 40 + r//3)
            base = tuple(max(0, min(255, v)) for v in base)
            pygame.draw.rect(surf, base, (gx, gy, tile, tile))
            # scatter 2-3 dark dots per tile as grass detail
            for _ in range(2):
                dx = rng.randint(2, tile-3)
                dy = rng.randint(2, tile-3)
                dot = tuple(max(0, v-20) for v in base)
                pygame.draw.circle(surf, dot, (gx+dx, gy+dy), 1)
    return surf



# 3. BUILDING PHASE  – auto-pipeline

STEPS = [
    ("C1", "Layout Planning",     "Backtracking"),
    ("C2", "Road Network",        "Genetic Algo"),
    ("C3", "Emergency Services", "k-center GA"),
    ("C4", "Ambulance Routing",   "A* Pathfinding"),
    ("C5", "Crime Prediction",    "K-Means + KNN"),
]

class BuildPhase:
    def __init__(self, screen, clock, rows, cols):
        self.screen  = screen
        self.clock   = clock
        self.W, self.H = screen.get_size()
        self.grid    = CityGrid(rows, cols)
        self.rows    = rows
        self.cols    = cols

        # Layout
        margin       = 10
        sidebar_w    = 260
        self.sidebar = pygame.Rect(self.W - sidebar_w, 0, sidebar_w, self.H)
        self.grid_area = pygame.Rect(0, 0, self.W - sidebar_w, self.H)

        self.tile = min((self.grid_area.w - margin*2) // cols,
                        (self.grid_area.h - margin*2) // rows, 72)
        self.tile = max(self.tile, 10)

        gw = self.tile * cols
        gh = self.tile * rows
        self.ox = self.grid_area.x + (self.grid_area.w - gw) // 2
        self.oy = self.grid_area.y + (self.grid_area.h - gh) // 2

        # Pre-render grass background
        self.grass_bg = make_grass_bg(gw, gh, max(self.tile, 8))

        # Algorithm results
        self.assignment      = {}
        self.road_edges      = set()
        self.ambulance_nodes = []
        self.road_colors      = {}  # (u,v) -> color
        self.route_path      = []
        self.risk_map        = {}
        self.police_nodes    = []
        self.violations      = []   # Rules broken in C1
        self.show_popup      = False

        # Pipeline state
        self.step_idx    = 0        # which of the 5 steps we are on
        self.step_done   = []       # list of completed step labels
        self.step_status = {}       # label -> "running" | "done" | "error"
        self.log         = ["Starting CityMind pipeline…"]
        self.show_grid   = True     # grid lines on until pipeline finishes
        self.all_done    = False
        self.thread      = None
        self.back_btn    = Button((self.W - 240, self.H - 50, 220, 38),
                                  "← Back to Menu", color=(40,40,70), font_size=15)
        self.report_btn  = Button((self.sidebar.x + 20, self.H - 120, self.sidebar.w - 40, 38),
                                  "⚠️ Conflict Report", color=(180, 60, 60), font_size=14)
        self.anim_t      = 0.0

        # Kick off step 1 immediately
        self._run_next_step()

    # helpers 
    def _log(self, msg):
        self.log.append(msg)
        if len(self.log) > 14:
            self.log = self.log[-14:]

    def _run_next_step(self):
        if self.step_idx >= len(STEPS):
            self.all_done  = True
            self.show_grid = False
            self._log("Pipeline complete! Grid lines removed.")
            return
        label, name, algo = STEPS[self.step_idx]
        self.step_status[label] = "running"
        self._log(f"▶ {label}: {name} ({algo})…")

        def worker():
            try:
                result = self._run_step(label)
                self._apply_result(label, result)
                self.step_status[label] = "done"
            except Exception as ex:
                self.step_status[label] = "error"
                self._log(f"  ✗ {label} error: {ex}")
            self.step_idx += 1
            self._run_next_step()

        self.thread = threading.Thread(target=worker, daemon=True)
        self.thread.start()

    def _run_step(self, label):
        g = self.grid
        if label == "C1":
            solver = C1.CSPSolver(g)
            res = solver.solve()
            # Update edge costs once zoning is set (Residential = 0.8 cost)
            g.recalculate_edge_costs()
            return res
        elif label == "C2":
            return C2.run_ga(g, pop_size=30, generations=60)
        elif label == "C3":
            return C3.run_ga(g, k=N_AMBULANCES, pop_size=30, generations=60)
        elif label == "C4":
            start   = self.ambulance_nodes[0] if self.ambulance_nodes else 0
            res_nodes = self.grid.nodes_of_type(RESIDENTIAL)
            targets = list(res_nodes)
            random.shuffle(targets)
            targets = targets[:min(4, len(targets))]
            if not targets:
                targets = [self.grid.node_count - 1]
            return C4.plan_route(self.grid, start, targets)
        elif label == "C5":
            return C5.run_pipeline(g, k_clusters=3, k_neighbours=5)

    def _apply_result(self, label, result):
        g = self.grid
        if label == "C1":
            assignment, viols = result
            self.violations = viols
            if assignment:
                # Build one by one for effect
                self._log("Building city blocks…")
                count = 0
                for idx, t in assignment.items():
                    self.grid.node_type[idx] = t
                    count += 1
                    # Slight delay for visual effect
                    time.sleep(0.04) 
                self.assignment = assignment
                self._log(f" Layout: {len(assignment)} zones placed.")
        elif label == "C2":
            chrom, score, edges = result
            self.road_edges = {(min(u,v), max(u,v))
                               for bit,(u,v,_) in zip(chrom, edges) if bit}
            self._log(f" Roads: {len(self.road_edges)} edges built (score={score:.1f})")
        elif label == "C3":
            placement, mm = result
            self.ambulance_nodes = placement
            for i in range(self.grid.node_count):
                if self.grid.node_type[i] == AMBULANCE_DEPOT and i not in placement[:3]:
                    self.grid.node_type[i] = RESIDENTIAL
            self._update_road_territories()
            self._log(f" Territories mapped to {len(placement)} buses.")
        elif label == "C4":
            path, cost = result
            self.route_path = path
            self._log(f" Mission analysis complete (cost={cost:.2f})")
        elif label == "C5":
            self.risk_map, self.police_nodes = result
            # Place police stations on the grid at the high-risk nodes
            for pnode in self.police_nodes:
                self.grid.node_type[pnode] = POLICE_STATION

            # Apply risk-level cost multipliers back to road edges so the
            # routing algorithms naturally avoid high-crime areas
            for node, level in self.risk_map.items():
                multiplier = 1.0
                if level == 2: multiplier = 3.0
                elif level == 1: multiplier = 1.5
                self.grid.set_risk(node, multiplier)

            counts = {0: 0, 1: 0, 2: 0}
            for v in self.risk_map.values():
                counts[v] = counts.get(v, 0) + 1
            self._log(f"  Risk – Low:{counts[0]} Med:{counts[1]} High:{counts[2]}")
            self._log(f"  {len(self.police_nodes)} police stations placed.")

    def _update_road_territories(self):
        """Coverage circles are now drawn in _draw_ambulances — nothing to do here."""
        pass

    # event handling 
    def handle(self, ev):
        if ev.type == pygame.QUIT: return False
        if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            if self.show_popup:
                self.show_popup = False
                return True
            return False

        if self.show_popup:
            # Click anywhere outside or on a 'Close' area to close
            if ev.type == pygame.MOUSEBUTTONDOWN:
                self.show_popup = False
            return True

        if self.back_btn.handle(ev): return False
        if self.violations and self.report_btn.handle(ev):
            self.show_popup = True
            return True
        return True

    # drawing 
    def draw(self, dt):
        self.anim_t += dt
        self.screen.fill(BG_DARK)

        # Grass background for grid area
        self.screen.blit(self.grass_bg, (self.ox, self.oy))

        self._draw_tiles()
        self._draw_roads()
        self._draw_ambulances()
        self._draw_police()
        self._draw_route()
        if self.show_grid:
            self._draw_grid_lines()
        self._draw_sidebar()
        self.back_btn.draw(self.screen)

        if self.violations:
            self.report_btn.draw(self.screen)

        if self.show_popup:
            self._draw_popup()

    def _cell_rect(self, r, c):
        return pygame.Rect(self.ox + c*self.tile, self.oy + r*self.tile,
                           self.tile, self.tile)

    def _draw_tiles(self):
        t = self.tile
        for r in range(self.rows):
            for c in range(self.cols):
                idx = self.grid.idx(r, c)
                nt  = self.grid.node_type[idx]
                if nt == EMPTY:
                    continue
                rect = self._cell_rect(r, c)
                # Scale buildings down slightly (85%) and center
                draw_size = int(t * 0.85)
                off = (t - draw_size) // 2
                sprite = SPR.get_tile(nt, draw_size)
                self.screen.blit(sprite, (rect.x + off, rect.y + off))

                # Risk tint
                if idx in self.risk_map and nt != EMPTY:
                    risk = self.risk_map[idx]
                    if risk > 0:
                        tint = pygame.Surface((draw_size, draw_size), pygame.SRCALPHA)
                        tint.fill(RISK_TINTS[risk])
                        self.screen.blit(tint, (rect.x + off, rect.y + off))

                # Flood indicator
                for e in self.grid.adj[idx]:
                    if e.is_flooded:
                        pygame.draw.rect(self.screen, (40,100,255), rect, width=3)
                        break

    def _draw_roads(self):
        """Draw roads using the same simple asphalt-line style as the simulation view."""
        if not self.road_edges:
            return

        t      = self.tile
        ox, oy = self.ox, self.oy
        hw     = max(6, t // 7)

        # Build an intersection adjacency from the active road edges — identical
        # to how Simulation._build_int_graph works so the visual is consistent.
        int_adj = {}
        for (u, v) in self.road_edges:
            i1, i2 = self.grid.get_road_int_pair(u, v)
            if i1 not in int_adj: int_adj[i1] = []
            if i2 not in int_adj: int_adj[i2] = []
            if i2 not in int_adj[i1]: int_adj[i1].append(i2)
            if i1 not in int_adj[i2]: int_adj[i2].append(i1)

        drawn_edges = set()
        for i1, neighbors in int_adj.items():
            r1, c1 = self.grid.int_pos(i1)
            x1, y1 = ox + c1 * t, oy + r1 * t
            for i2 in neighbors:
                ekey = tuple(sorted((i1, i2)))
                if ekey in drawn_edges:
                    continue
                drawn_edges.add(ekey)
                r2, c2 = self.grid.int_pos(i2)
                x2, y2 = ox + c2 * t, oy + r2 * t
                pygame.draw.line(self.screen, ROAD_COL, (x1, y1), (x2, y2), hw)

    def _draw_route(self):
        # No movement animation as per user request
        pass

    def _draw_ambulances(self):
        """Draw each depot as a translucent coverage circle plus a small sprite."""
        t      = self.tile
        # Sprite is half the tile — noticeably smaller than before
        sz     = max(t // 2, 8)
        ox, oy = self.ox, self.oy

        # Pass 1 — coverage circles (drawn first so sprites sit on top)
        for i, node in enumerate(self.ambulance_nodes):
            r, c   = self.grid.pos(node)
            cx     = ox + c * t + t // 2
            cy     = oy + r * t + t // 2
            color  = AMB_COLORS[i % len(AMB_COLORS)]
            radius = (max(self.cols, self.rows) * t) // 2   # halved city-wide coverage radius

            territory = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            pygame.draw.circle(territory, (*color, 30), (radius, radius), radius)
            pygame.draw.circle(territory, (*color, 90), (radius, radius), radius, 2)
            self.screen.blit(territory, (cx - radius, cy - radius))

        # Pass 2 — ambulance sprites on top of the circles
        for i, node in enumerate(self.ambulance_nodes):
            r, c   = self.grid.pos(node)
            ax     = ox + c * t + (t - sz) // 2
            ay     = oy + r * t + (t - sz) // 2
            color  = AMB_COLORS[i % len(AMB_COLORS)]
            cx, cy = ax + sz // 2, ay + sz // 2

            # Thin coloured ring around the sprite
            pygame.draw.circle(self.screen, color, (cx, cy), sz // 2 + 3, 2)
            self.screen.blit(SPR.get_ambulance(sz), (ax, ay))

    def _draw_police(self):
        """Draw police cars parked at the police stations."""
        t      = self.tile
        sz     = max(t // 2, 8)
        ox, oy = self.ox, self.oy

        for node in self.police_nodes:
            r, c   = self.grid.pos(node)
            ax     = ox + c * t + (t - sz) // 2
            ay     = oy + r * t + (t - sz) // 2
            cx, cy = ax + sz // 2, ay + sz // 2

            # Thin blue ring around the sprite
            pygame.draw.circle(self.screen, (50, 100, 255), (cx, cy), sz // 2 + 3, 2)
            self.screen.blit(SPR.get_police(sz), (ax, ay))

    def _draw_grid_lines(self):
        t   = self.tile
        ox, oy = self.ox, self.oy
        gw  = t * self.cols
        gh  = t * self.rows
        for r in range(self.rows + 1):
            y = oy + r * t
            pygame.draw.line(self.screen, GRID_COL, (ox, y), (ox+gw, y), 1)
        for c in range(self.cols + 1):
            x = ox + c * t
            pygame.draw.line(self.screen, GRID_COL, (x, oy), (x, oy+gh), 1)

    def _draw_sidebar(self):
        draw_panel(self.screen, self.sidebar,
                   color=(14, 22, 55, 240), radius=0)
        pygame.draw.line(self.screen, ACCENT,
                         (self.sidebar.x, 0), (self.sidebar.x, self.H), 2)

        # Title
        draw_mario_text(self.screen, "Built by Bob the Builder",
                  self.sidebar.centerx, 18,
                  size=11, color=PRIMARY, center=True)
        draw_mario_text(self.screen, "Protected by Punjab Police",
                  self.sidebar.centerx, 42,
                  size=9, color=(150,180,255), center=True)

        # Steps
        sy = 100
        for i, (label, name, algo) in enumerate(STEPS):
            status = self.step_status.get(label, "pending")
            col = (140, 160, 200) # pending
            if status == "done":    col = (100, 255, 120) # vibrant green
            if status == "running": col = (255, 240, 80)  # bright yellow

            row_rect = pygame.Rect(self.sidebar.x+10, sy-6, self.sidebar.w-20, 42)
            bg_col = (18, 28, 65)
            if status == "running":
                bg_col = (45, 55, 105)
            pygame.draw.rect(self.screen, bg_col, row_rect, border_radius=10)

            chk_rect = pygame.Rect(self.sidebar.x+18, sy+4, 24, 24)
            pygame.draw.rect(self.screen, (35, 55, 105), chk_rect, border_radius=6)
            if status == "done":
                pygame.draw.rect(self.screen, (80, 220, 100), chk_rect, border_radius=6)
                draw_text(self.screen, "✓", chk_rect.centerx, chk_rect.centery-1, 18, WHITE, center=True, bold=True)
            elif status == "running":
                pygame.draw.rect(self.screen, (255, 240, 80), chk_rect, width=2, border_radius=6)

            draw_text(self.screen, name, self.sidebar.x+54, sy+5, size=16, 
                      color=col if status != "pending" else (130,140,165), 
                      bold=(status in ("running", "done")))
            sy += 64

        self._draw_legend()

    def _draw_legend(self):
        # Position at the bottom of the sidebar
        ly = self.H - 340
        draw_text(self.screen, "CITY LEGEND", self.sidebar.centerx, ly,
                  size=15, color=PRIMARY, center=True, bold=True)
        ly += 25

        # Zones 
        draw_text(self.screen, "Building Zones", self.sidebar.x + 15, ly, size=13, color=ACCENT, bold=True)
        ly += 22
        zone_types = [RESIDENTIAL, HOSPITAL, SCHOOL, INDUSTRIAL, POWER_PLANT, AMBULANCE_DEPOT]
        # Draw in two columns to save space
        col1, col2 = zone_types[:3], zone_types[3:]
        for i in range(3):
            # Col 1
            t1 = col1[i]
            spr1 = SPR.get_tile(t1, 18)
            self.screen.blit(spr1, (self.sidebar.x + 15, ly - 2))
            draw_text(self.screen, TYPE_NAMES[t1], self.sidebar.x + 38, ly - 1, size=11, color=WHITE)
            # Col 2
            t2 = col2[i]
            spr2 = SPR.get_tile(t2, 18)
            self.screen.blit(spr2, (self.sidebar.x + 110, ly - 2))
            draw_text(self.screen, TYPE_NAMES[t2], self.sidebar.x + 133, ly - 1, size=11, color=WHITE)
            ly += 20

        ly += 10
        # Bus Territories 
        draw_text(self.screen, "Bus Territories", self.sidebar.x + 15, ly, size=13, color=ACCENT, bold=True)
        ly += 20
        for i, color in enumerate(AMB_COLORS):
            pygame.draw.rect(self.screen, color, (self.sidebar.x + 15, ly, 12, 12), border_radius=3)
            draw_text(self.screen, f"Bus {i+1} Zone", self.sidebar.x + 32, ly - 2, size=11, color=color, bold=True)
            ly += 18

        ly += 10
        # Crime Heatmap 
        draw_text(self.screen, "Crime Heatmap", self.sidebar.x + 15, ly, size=13, color=ACCENT, bold=True)
        ly += 20
        risk_labels = [("Low", (100, 255, 120)), ("Medium", (255, 240, 80)), ("High (Crime)", (255, 100, 100))]
        for i, (label, col) in enumerate(risk_labels):
            # Draw a small tinted box
            pygame.draw.rect(self.screen, col, (self.sidebar.x + 15, ly, 12, 12), border_radius=3)
            draw_text(self.screen, label, self.sidebar.x + 32, ly - 2, size=11, color=col)
            ly += 18

    def _draw_popup(self):
        # Semi-transparent overlay
        overlay = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        self.screen.blit(overlay, (0, 0))

        # Popup box
        pw, ph = 500, 400
        px, py = (self.W - pw)//2, (self.H - ph)//2
        panel = pygame.Rect(px, py, pw, ph)
        draw_panel(self.screen, panel, color=(20, 30, 60, 250), radius=16)
        pygame.draw.rect(self.screen, (180, 60, 60), panel, width=3, border_radius=16)

        draw_text(self.screen, "Mathematical Conflict Report", px + pw//2, py + 25,
                  size=22, color=WHITE, center=True, bold=True)
        draw_text(self.screen, "The following rules were mathematically difficult to satisfy:", 
                  px + 30, py + 65, size=14, color=(160, 180, 255))

        # List violations
        vy = py + 100
        if not self.violations:
            draw_text(self.screen, "• No violations! Perfect layout found.", px + 40, vy, size=15, color=(100, 255, 120))
        else:
            for i, v in enumerate(self.violations[:10]): # Limit to 10 for display
                draw_text(self.screen, f"• {v}", px + 40, vy, size=13, color=(255, 180, 180))
                vy += 22
            if len(self.violations) > 10:
                draw_text(self.screen, f"...and {len(self.violations)-10} more.", px + 40, vy, size=13, color=(200, 200, 200))

        draw_text(self.screen, "System Action: Min-Conflicts Repair applied.", px + 30, py + ph - 70, 
                  size=14, color=PRIMARY, bold=True)
        draw_text(self.screen, "Click anywhere to close", px + pw//2, py + ph - 30, 
                  size=12, color=(120, 130, 160), center=True)



# ENTRY POINT

def run(screen, clock, global_state=None):
    config = setup_screen(screen, clock)
    if config is None:
        return
    rows, cols = config

    bp = BuildPhase(screen, clock, rows, cols)
    running = True
    while running:
        dt = clock.tick(FPS) / 1000.0
        for ev in pygame.event.get():
            if not bp.handle(ev):
                running = False
        bp.draw(dt)
        pygame.display.flip()

    # Save to global state for simulation
    if global_state is not None and bp.all_done:
        global_state.grid = bp.grid
        global_state.road_edges = bp.road_edges
        global_state.ambulance_nodes = bp.ambulance_nodes
        global_state.police_nodes = bp.police_nodes
        global_state.risk_map = bp.risk_map
        global_state.rows = rows
        global_state.cols = cols
        global_state.built = True


if __name__ == "__main__":
    pygame.init()
    _screen = pygame.display.set_mode((1200, 750))
    pygame.display.set_caption("Bob the Builder – Build City")
    _clock = pygame.time.Clock()
    run(_screen, _clock)
    pygame.quit()

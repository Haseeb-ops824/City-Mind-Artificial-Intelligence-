import pygame
import sys
import random
import threading
import time
import math
from .core.city_grid import CityGrid
from .core.constants import (
    AMBULANCE_DEPOT,
    EMPTY,
    HOSPITAL,
    INDUSTRIAL,
    INF,
    POLICE_STATION,
    POWER_PLANT,
    RESIDENTIAL,
    SCHOOL,
    TYPE_NAMES,
)
from . import sprites as SPR
from .ui import Button, Spinner, draw_text, draw_mario_text, PRIMARY, WHITE, BLACK, ACCENT
from .algorithms import layout_csp as C1
from .algorithms import roads_ga as C2
from .algorithms import ambulance_ga as C3
from .algorithms import routing_astar as C4
from .algorithms import crime_ml as C5

FPS = 60

class RainDrop:
    def __init__(self, w, h):
        self.x = random.randint(0, w)
        self.y = random.randint(-h, 0)
        self.speed = random.randint(400, 700)
        self.len = random.randint(10, 20)
    def update(self, dt, h):
        self.y += self.speed * dt
        if self.y > h:
            self.y = random.randint(-50, 0)
            self.x = random.randint(0, 800)

class MovingEntity:
    def __init__(self, start_int, grid, tile, ox, oy):
        self.grid = grid
        self.int_node = start_int
        self.tile = tile
        self.ox, self.oy = ox, oy
        r, c = grid.int_pos(start_int)
        self.px, self.py = ox + c * tile, oy + r * tile
        self.target_px, self.target_py = self.px, self.py
        self.path = []
        self.speed = 120.0
        self.moving = False

    def update(self, dt, flooded_int_segments=set()):
        if not self.moving and self.path:
            next_int = self.path[0]
            next_segment = tuple(sorted((self.int_node, next_int)))
            # Block entry: do NOT move onto a flooded road segment 
            if next_segment in flooded_int_segments:
                return  # Wait at current intersection until flood clears
            self.path.pop(0)
            r, c = self.grid.int_pos(next_int)
            self.target_px = self.ox + c * self.tile
            self.target_py = self.oy + r * self.tile
            self.moving = True
            self.current_segment = next_segment
            self.int_node = next_int

        if self.moving:
            # Freeze mid-road: stop dead if the segment under the vehicle floods 
            current_segment = getattr(self, 'current_segment', None)
            if current_segment and current_segment in flooded_int_segments:
                return  # Halt completely – do not advance even a pixel

            dx = self.target_px - self.px
            dy = self.target_py - self.py
            dist = math.sqrt(dx*dx + dy*dy)
            if dist < 2:
                self.px, self.py = self.target_px, self.target_py
                self.moving = False
            else:
                self.px += (dx/dist) * self.speed * dt
                self.py += (dy/dist) * self.speed * dt


class Ambulance(MovingEntity):
    # States: 0:IDLE, 1:RESPONDING, 2:AT_SCENE, 3:TRANSPORTING, 4:AT_HOSPITAL
    def __init__(self, start_int, depot_int, grid, tile, ox, oy):
        super().__init__(start_int, grid, tile, ox, oy)
        self.depot_int = depot_int
        self.state = 0
        self.target_emergency = None # (node_idx)
        self.wait_timer = 0
        self.siren_t = 0

    def update(self, dt, floods=set()):
        super().update(dt, floods)
        if self.state in [1, 3]: self.siren_t += dt
        
        if not self.moving:
            if self.state == 1: # Arrived at House
                self.state = 2
                self.wait_timer = 3.0 # 3s treatment
                self.log_msg = f"Ambulance treating at {self.target_emergency}..."
            elif self.state == 2: # Treating
                self.wait_timer -= dt
                if self.wait_timer <= 0:
                    self.state = 3 # Transport to hospital
                    self.log_msg = "Treatment done, heading to hospital."
            elif self.state == 3: # Arrived at Hospital
                self.state = 4 # Dropping off patient
                self.wait_timer = 2.0 # 2s dropoff
                self.log_msg = "Arrived at hospital, dropping off patient."
            elif self.state == 4: # Dropping off
                self.wait_timer -= dt
                if self.wait_timer <= 0:
                    self.state = 0 # Available immediately from hospital
                    self.log_msg = "Patient dropped off. Available for dispatch."


class PoliceCar(MovingEntity):
    def __init__(self, start_int, depot_int, grid, tile, ox, oy):
        super().__init__(start_int, grid, tile, ox, oy)
        self.depot_int = depot_int
        self.speed = 80.0
        self.state = 0 # 0:Patrol, 1:Responding
        self.siren_t = 0

    def update(self, dt, floods=set()):
        super().update(dt, floods)
        if self.state == 1: self.siren_t += dt
        if not self.moving and not self.path:
            # Patrol high-risk zones
            pass

class Car(MovingEntity):
    def __init__(self, start_int, grid, tile, ox, oy):
        super().__init__(start_int, grid, tile, ox, oy)
        self.speed = 80.0
        self.idle_timer = random.uniform(5, 15) # Cars move less
        self.industrial_bias = 0.8 # 80% chance to go to work

def setup_simulation(screen, clock):
    """Prompt user for Rows, Cols, and Duration (Days) if city not pre-built."""
    W, H = screen.get_size()
    rows_sp = Spinner(W//2 - 122, H//2 - 100, "Rows", 12, 5, 30, w=244)
    cols_sp = Spinner(W//2 - 122, H//2 - 40, "Cols", 12, 5, 30, w=244)
    days_sp = Spinner(W//2 - 122, H//2 + 20, "Days", 1, 1, 10, w=244)
    
    start = Button((W//2 - 122, H//2 + 80, 244, 44), 
                  "Start Simulation →", color=(40, 100, 150), font_size=20)
    
    while True:
        dt = clock.tick(FPS) / 1000.0
        mouse = pygame.mouse.get_pos()
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if ev.type == pygame.MOUSEBUTTONDOWN:
                if start.rect.collidepoint(mouse):
                    return rows_sp.value, cols_sp.value, days_sp.value
            rows_sp.handle(ev)
            cols_sp.handle(ev)
            days_sp.handle(ev)

        screen.fill((15, 25, 45))
        
        # Panel
        from .ui import draw_panel
        panel = pygame.Rect(W//2 - 130, H//2 - 140, 260, 300)
        draw_panel(screen, panel, color=(14, 24, 60, 220), radius=16)
        pygame.draw.rect(screen, PRIMARY, panel, width=2, border_radius=16)
        
        draw_mario_text(screen, "Built by Bob the Builder", W//2, H//2 - 180, size=13, color=PRIMARY, center=True)
        draw_mario_text(screen, "Protected by Punjab Police", W//2, H//2 - 155, size=10, color=(160,190,255), center=True)
        rows_sp.draw(screen)
        cols_sp.draw(screen)
        days_sp.draw(screen)
        start.draw(screen)
        pygame.display.flip()

def auto_build_city(rows, cols, global_state):
    """Quick background build if user skipped Build Mode."""
    grid = CityGrid(rows, cols)
    # Step 1: Layout WITHOUT depots initially
    solver = C1.CSPSolver(grid)
    assign, _ = solver.solve()
    for idx, t in assign.items():
        grid.node_type[idx] = t
        
    # Step 2: Roads from GA
    chrom, _, all_edges = C2.run_ga(grid, generations=60) 
    edges = { tuple(sorted((all_edges[i][0], all_edges[i][1]))) for i, bit in enumerate(chrom) if bit == 1 }
    
    # Enforce minimum 2 roads
    if len(edges) < 2:
        for i in range(len(all_edges)):
            edges.add(tuple(sorted((all_edges[i][0], all_edges[i][1]))))
            if len(edges) >= 2: break
    
    # FULL CONNECTIVITY: ensure EVERY cell has at least one road, and the INTERSECTION graph is connected.
    # 1. Ensure every cell has at least one road
    for i in range(grid.node_count):
        has_edge = any(i == u or i == v for (u, v) in edges)
        if not has_edge:
            nb = grid.neighbours(i)[0]
            edges.add(tuple(sorted((i, nb))))

    # 2. Build valid intersection graph (all possible internal boundaries)
    valid_int_adj = {}
    for u in range(grid.node_count):
        for v in grid.neighbours(u):
            if u < v:
                i1, i2 = grid.get_road_int_pair(u, v)
                if i1 not in valid_int_adj: valid_int_adj[i1] = []
                if i2 not in valid_int_adj: valid_int_adj[i2] = []
                valid_int_adj[i1].append(i2)
                valid_int_adj[i2].append(i1)

    # 3. Helpers to work with active intersection graph
    def get_int_adj(edge_set):
        adj = {}
        for (u, v) in edge_set:
            i1, i2 = grid.get_road_int_pair(u, v)
            if i1 not in adj: adj[i1] = []
            if i2 not in adj: adj[i2] = []
            adj[i1].append(i2)
            adj[i2].append(i1)
        return adj

    def get_int_comps(adj):
        visited = set()
        comps = []
        for node in adj:
            if node in visited: continue
            comp = []
            q = [node]
            visited.add(node)
            while q:
                curr = q.pop(0)
                comp.append(curr)
                for nb in adj[curr]:
                    if nb not in visited:
                        visited.add(nb)
                        q.append(nb)
            comps.append(comp)
        return comps

    def int_edge_to_cell_edge(i1, i2):
        r1, c1_ = grid.int_pos(i1)
        r2, c2_ = grid.int_pos(i2)
        if r1 == r2: # Horizontal
            c = min(c1_, c2_)
            return tuple(sorted((grid.idx(r1 - 1, c), grid.idx(r1, c))))
        else: # Vertical
            r = min(r1, r2)
            return tuple(sorted((grid.idx(r, c1_ - 1), grid.idx(r, c1_))))

    # 4. Bridge disjoint intersection components
    while True:
        int_adj = get_int_adj(edges)
        comps = get_int_comps(int_adj)
        if len(comps) <= 1:
            break
            
        comps.sort(key=len, reverse=True)
        c1, c2 = comps[0], comps[-1]
        
        # BFS to find shortest path in valid_int_adj
        q = [(n, []) for n in c1]
        visited = set(c1)
        path = None
        
        target_set = set(c2)
        while q:
            curr, p = q.pop(0)
            if curr in target_set:
                path = p
                break
            for nb in valid_int_adj.get(curr, []):
                if nb not in visited:
                    visited.add(nb)
                    q.append((nb, p + [(curr, nb)]))
                    
        if path:
            for i1, i2 in path:
                edges.add(int_edge_to_cell_edge(i1, i2))
        else:
            break


    # Step 5: Crime Risk Model
    risk_map, police_nodes = C5.run_pipeline(grid, k_neighbours=5)
    global_state.police_nodes = police_nodes
    
    for pnode in police_nodes:
        grid.node_type[pnode] = POLICE_STATION
    
    # FEEDBACK LOOP: Apply risk levels back to the graph as cost multipliers
    for node, level in risk_map.items():
        multiplier = 1.0
        if level == 2: multiplier = 3.0 # High risk = 3x cost
        elif level == 1: multiplier = 1.5 # Med risk = 1.5x cost
        grid.set_risk(node, multiplier)

    # Step 3: Ambulance GA
    placement, _ = C3.run_ga(grid, k=3, pop_size=30, generations=60)
    global_state.ambulance_nodes = placement

    # Convert all rejected candidate depots back into residential buildings
    for i in range(grid.node_count):
        if grid.node_type[i] == AMBULANCE_DEPOT and i not in placement[:3]:
            grid.node_type[i] = RESIDENTIAL
    
    # Place 2 Police Stations randomly from high-risk or central nodes
    potential_police = [i for i, risk in risk_map.items() if risk >= 1]
    if not potential_police: potential_police = [i for i in range(grid.node_count) if grid.node_type[i] == EMPTY]
    
    import random
    for i in random.sample(potential_police, min(2, len(potential_police))):
        grid.node_type[i] = POLICE_STATION
        
    global_state.grid = grid
    global_state.road_edges = list(edges)
    global_state.ambulance_nodes = placement[:3]
    global_state.risk_map = risk_map
    global_state.rows = rows
    global_state.cols = cols
    global_state.built = True

class Simulation:
    def __init__(self, screen, clock, global_state, duration_days):
        self.screen = screen
        self.clock = clock
        self.gs = global_state
        self.grid = global_state.grid
        self.rows = global_state.rows
        self.cols = global_state.cols
        self.duration_days = duration_days
        
        self.W, self.H = screen.get_size()
        self.sidebar_w = 260
        self.grid_area = pygame.Rect(0, 0, self.W - self.sidebar_w, self.H)
        
        self.tile = min((self.grid_area.w - 20) // self.cols, (self.grid_area.h - 20) // self.rows, 72)
        self.ox = (self.grid_area.w - self.tile * self.cols) // 2
        self.oy = (self.grid_area.h - self.tile * self.rows) // 2
        
        # State
        self.day_time = 0.0 # 0 to 60.0
        self.current_day = 1
        self.running = True
        self.paused = False
        
        # Entities & Events Containers
        self.ambulances = []
        self.cars = []
        self.emergencies = []
        self.floods = set()
        self.flood_timer = 0
        self.flood_int_edges = set() # Pre-computed for speed logic
        self.emergency_timer = 0
        self.log = ["Simulation started..."]
        
        # Initialize Ambulances from 3 DEPOTS only
        hospitals = self.grid.nodes_of_type(HOSPITAL)
        self.hospital_ints = []
        for h in hospitals:
            r, c = self.grid.pos(h)
            self.hospital_ints.append(self.grid.int_idx(r, c)) # Corner of hospital

        depots = global_state.ambulance_nodes[:3] # Strictly 3
        self.depot_ints = []
        for d in depots:
            r, c = self.grid.pos(d)
            di = self.grid.int_idx(r, c)
            self.depot_ints.append(di)
            self.ambulances.append(Ambulance(di, di, self.grid, self.tile, self.ox, self.oy))
            
        # Spawn 10 Police Cars distributed across police stations (if any) or depots
        police_stations = self.grid.nodes_of_type(POLICE_STATION)
        self.police_ints = []
        for ps in police_stations:
            r, c = self.grid.pos(ps)
            self.police_ints.append(self.grid.int_idx(r, c))
            
        spawn_hubs = self.police_ints if self.police_ints else self.depot_ints
        self.police = []
        for i in range(10):
            hub = spawn_hubs[i % len(spawn_hubs)]
            self.police.append(PoliceCar(hub, hub, self.grid, self.tile, self.ox, self.oy))

        # Intersection Graph for Pathfinding
        self.int_adj = {} # intersection_idx -> list of neighbors
        self._build_int_graph()

        # Traffic Tracking: edge_key -> intensity
        self.traffic_map = {} 

        # Spawn initial cars
        int_nodes = list(self.int_adj.keys())
        for _ in range(15):
            if int_nodes:
                self.cars.append(Car(random.choice(int_nodes), self.grid, self.tile, self.ox, self.oy))

        # Event timers
        self.emergency_timer = 0
        self.flood_timer = 0
        self.robbery_timer = 0
        self.rain_drops = [RainDrop(self.W, self.H) for _ in range(150)]
        self.is_raining = False
        self.active_robbery = None # (node_idx, [police_cars])
        
        # UI
        self.back_btn = Button((self.W - 240, self.H - 50, 220, 38), "← Stop & Exit", color=(70, 40, 40))
        
    def _build_int_graph(self):
        """Build intersection graph from ROAD EDGES ONLY.
        
        Vehicles can only travel on actual roads.
        Full connectivity is guaranteed upstream by auto_build_city.
        """
        for (u, v) in self.gs.road_edges:
            i1, i2 = self.grid.get_road_int_pair(u, v)
            if i1 not in self.int_adj: self.int_adj[i1] = []
            if i2 not in self.int_adj: self.int_adj[i2] = []
            if i2 not in self.int_adj[i1]:
                self.int_adj[i1].append(i2)
            if i1 not in self.int_adj[i2]:
                self.int_adj[i2].append(i1)

    def _int_astar(self, start_i, target_i):
        """Simple A* on intersection graph with flood penalties."""
        import heapq
        q = [(0, start_i, [])]
        vis = {start_i: 0}
        while q:
            cost, u, path = heapq.heappop(q)
            if u == target_i: return path
            for v in self.int_adj.get(u, []):
                # Penalty for flooded edges: 1.4x cost (simulates 70% speed)
                edge = tuple(sorted((u, v)))
                is_flooded = edge in self.flood_int_edges
                step_cost = 1.4 if is_flooded else 1.0
                
                new_cost = cost + step_cost
                if v not in vis or new_cost < vis[v]:
                    vis[v] = new_cost
                    heapq.heappush(q, (new_cost, v, path + [v]))
        return None
        
    def _get_ambient_color(self):
        """Calculate ambient light based on day_time (0-60s)."""
        t = self.day_time
        # 0-15s: Dawn (Orange/Pink)
        # 15-45s: Day (Clear)
        # 45-60s: Dusk/Night (Dark Blue)
        if t < 15:
            # Dawn transition
            factor = t / 15.0
            return (int(50*(1-factor)), int(30*(1-factor)), 0, 80)
        elif t < 45:
            return (0, 0, 0, 0) # Full day
        else:
            # Night transition
            factor = (t - 45) / 15.0
            return (10, 10, 40, int(160 * factor))

    def update(self, dt):
        if self.paused: return
        
        self.day_time += dt
        if self.day_time >= 60.0:
            self.day_time = 0
            self.current_day += 1
            if self.current_day > self.duration_days:
                self.running = False

        # 1. Spawn Emergencies
        self.emergency_timer += dt
        if self.emergency_timer > random.uniform(8, 15):
            self.emergency_timer = 0
            res_nodes = self.grid.nodes_of_type(RESIDENTIAL)
            if res_nodes:
                node = random.choice(res_nodes)
                if node not in self.emergencies:
                    self.emergencies.append(node)
                    self.log.append(f"Medical alert at {self.grid.pos(node)}")
        
        # Dispatch logic: constant check
        for node in self.emergencies[:]:
            self._dispatch_ambulance(node)

        # 1.5 Spawn Robbery (Crime Event)
        self.robbery_timer += dt
        if not self.active_robbery and self.robbery_timer > random.uniform(30, 60):
            self.robbery_timer = 0
            crime_node = random.randint(0, self.grid.node_count - 1)
            self.active_robbery = (crime_node, 10.0) # 10s duration
            self.log.append(f"POLICE: Robbery in progress at {self.grid.pos(crime_node)}!")
            
            # Dispatch the 2 closest police vans
            row_index, col_index = self.grid.pos(crime_node)
            crime_intersection = self.grid.int_idx(row_index, col_index)
            
            # Any police car in state 0 (patrolling/idle) can be interrupted and dispatched
            available_police = [police_car for police_car in self.police if police_car.state == 0]
            
            dispatch_candidates = []
            for police_car in available_police:
                path_to_crime = self._int_astar(police_car.int_node, crime_intersection)
                if path_to_crime is not None:
                    dispatch_candidates.append((len(path_to_crime), police_car, path_to_crime))
            
            dispatch_candidates.sort(key=lambda item: item[0])
            for _, dispatched_police, route in dispatch_candidates[:2]:
                dispatched_police.path = route
                dispatched_police.state = 1

        if self.active_robbery:
            node, ttl = self.active_robbery
            ttl -= dt
            if ttl <= 0: self.active_robbery = None
            else: self.active_robbery = (node, ttl)

        # 2. Weather & Flooding
        if self.is_raining:
            for d in self.rain_drops: d.update(dt, self.H)
        
        self.flood_timer += dt
        if self.flood_timer > 30: 
            self.flood_timer = 0
            self.is_raining = not self.is_raining
            if self.is_raining:
                self.log.append("Weather alert: Heavy rain!")
                # Flood a contiguous zone: BFS from one random road edge
                # expanding until 10% of all road edges are covered.
                all_road_edges = list(self.gs.road_edges)
                target_count = max(1, int(len(all_road_edges) * 0.10))

                # Build an adjacency map: road-edge -> neighbouring road-edges
                # Two road edges are neighbours if they share a grid node.
                edge_neighbours = {e: [] for e in all_road_edges}
                node_to_edges = {}
                for e in all_road_edges:
                    for node in e:
                        node_to_edges.setdefault(node, []).append(e)
                for e in all_road_edges:
                    seen = set()
                    for node in e:
                        for other in node_to_edges.get(node, []):
                            if other != e and other not in seen:
                                seen.add(other)
                                edge_neighbours[e].append(other)

                # BFS expansion from a random seed edge
                seed = random.choice(all_road_edges)
                flooded_set = {seed}
                frontier = [seed]
                while len(flooded_set) < target_count and frontier:
                    next_frontier = []
                    random.shuffle(frontier)
                    for edge in frontier:
                        for nb_edge in edge_neighbours[edge]:
                            if nb_edge not in flooded_set:
                                flooded_set.add(nb_edge)
                                next_frontier.append(nb_edge)
                                if len(flooded_set) >= target_count:
                                    break
                        if len(flooded_set) >= target_count:
                            break
                    frontier = next_frontier

                for edge in flooded_set:
                    i, nb = edge[0], edge[1]
                    ekey = tuple(sorted((i, nb)))
                    self.floods.add(ekey)
                    self.grid.set_flood(i, nb, True)
                    self.flood_int_edges.add(
                        tuple(sorted(self.grid.get_road_int_pair(i, nb)))
                    )
                # Immediately reroute any entity whose path now crosses a flooded segment
                self._reroute_all_on_flood()
            else:
                for (u, v) in self.floods: self.grid.set_flood(u, v, False)
                self.floods.clear()
                self.flood_int_edges.clear()
                self.log.append("Flooding has receded.")
                # Reroute everyone now that roads are clear
                self._reroute_all_on_flood()

        # 3. Update Entities
        for amb in self.ambulances:
            # State Management
            if not amb.moving and not amb.path:
                if amb.state == 3: # Transporting to NEAREST hospital
                    best_h = min(self.hospital_ints, key=lambda h: len(self._int_astar(amb.int_node, h) or [0]*999), default=amb.int_node)
                    amb.path = self._int_astar(amb.int_node, best_h)

            # CLEAR EMERGENCY when arrived
            if amb.state == 2 and amb.target_emergency in self.emergencies:
                self.emergencies.remove(amb.target_emergency)

            # Flood-stuck detection 
            # If this ambulance is RESPONDING but halted by a flood AND has
            # no remaining viable (non-flooded) path, release the emergency
            # so another ambulance can try to cover it.
            if amb.state == 1 and self._is_flood_stuck(amb):
                stuck_emergency = amb.target_emergency
                self.log.append(
                    f"Ambulance FLOOD-BLOCKED near {self.grid.pos(amb.int_node)}! "
                    f"Releasing emergency for re-dispatch."
                )
                amb.state = 0
                amb.target_emergency = None
                amb.path = []
                # Re-queue the emergency if it is still outstanding
                if stuck_emergency is not None and stuck_emergency not in self.emergencies:
                    self.emergencies.append(stuck_emergency)

            if amb.moving:
                edge = tuple(sorted((amb.int_node, amb.path[0] if amb.path else amb.int_node)))
                self.traffic_map[edge] = self.traffic_map.get(edge, 0) + 1
            amb.update(dt, self.flood_int_edges)

        for p in self.police:
            # Police flood-stuck detection & rerouting 
            if p.state == 1 and self._is_flood_stuck(p):
                self.log.append(
                    f"Police FLOOD-BLOCKED near {self.grid.pos(p.int_node)}! "
                    f"Returning to depot."
                )
                depot_path = self._int_astar(p.int_node, p.depot_int)
                p.path  = depot_path if depot_path else []
                p.state = 0
            elif p.path and self._path_has_flood(p):
                # Path is still valid but goes through a flood — reroute
                target = p.path[-1]
                new_path = self._int_astar(p.int_node, target)
                if new_path:
                    p.path = new_path
                    self.log.append("Police rerouted around flood.")

            if not p.moving and not p.path:
                if p.state == 1:
                    # Finished responding, return to patrol mode
                    p.state = 0
                
                # Localised patrol: pick a random intersection near their assigned station
                dr, dc = self.grid.pos(p.depot_int)
                local_ints = []
                for i in self.int_adj.keys():
                    ir, ic = self.grid.pos(i)
                    if abs(ir - dr) + abs(ic - dc) <= 15: # Within ~15 block radius
                        local_ints.append(i)
                
                if not local_ints: local_ints = list(self.int_adj.keys())
                target_int = random.choice(local_ints)
                p.path = self._int_astar(p.int_node, target_int)
            p.update(dt, self.flood_int_edges)

        for car in self.cars: 
            if not car.path and not car.moving:
                car.idle_timer -= dt
                if car.idle_timer <= 0:
                    car.idle_timer = random.uniform(5, 12)
                    # Industrial area bias
                    if random.random() < car.industrial_bias:
                        ind_nodes = self.grid.nodes_of_type(INDUSTRIAL)
                        if ind_nodes:
                            target_node = random.choice(ind_nodes)
                            tr, tc = self.grid.pos(target_node)
                            car.path = self._int_astar(car.int_node, self.grid.int_idx(tr, tc))
                    if not car.path:
                        target_int = random.choice(list(self.int_adj.keys()))
                        car.path = self._int_astar(car.int_node, target_int)
            if car.moving:
                edge = tuple(sorted((car.int_node, car.path[0] if car.path else car.int_node)))
                self.traffic_map[edge] = self.traffic_map.get(edge, 0) + 1.2
            car.update(dt, self.flood_int_edges)

        # Traffic decay
        for k in list(self.traffic_map.keys()):
            self.traffic_map[k] *= 0.98

    def _path_has_flood(self, entity):
        """Return True if any upcoming segment in entity.path crosses a flooded intersection edge."""
        if not self.flood_int_edges or not entity.path:
            return False
        prev = entity.int_node
        for nxt in entity.path:
            seg = tuple(sorted((prev, nxt)))
            if seg in self.flood_int_edges:
                return True
            prev = nxt
        return False

    def _reroute_all_on_flood(self):
        """Recalculate paths for every ambulance and police car whose
        current planned route passes through a now-flooded segment."""
        # Ambulances 
        for amb in self.ambulances:
            if not amb.path:
                continue
            if not self._path_has_flood(amb):
                continue
            # Determine destination
            if amb.state == 1 and amb.target_emergency is not None:
                r, c = self.grid.pos(amb.target_emergency)
                corners = [
                    self.grid.int_idx(r,   c),   self.grid.int_idx(r,   c+1),
                    self.grid.int_idx(r+1, c),   self.grid.int_idx(r+1, c+1),
                ]
                best_path, best_len = None, 999999
                for ci in corners:
                    p = self._int_astar(amb.int_node, ci)
                    if p and len(p) < best_len:
                        best_path, best_len = p, len(p)
                if best_path:
                    amb.path = best_path
                    self.log.append(
                        f"Ambulance rerouted around flood → {self.grid.pos(amb.target_emergency)}"
                    )
                else:
                    self.log.append(
                        f"Ambulance FLOOD-BLOCKED: no route to {self.grid.pos(amb.target_emergency)}!"
                    )
            elif amb.state == 3:  # transporting to hospital
                best_h = min(
                    self.hospital_ints,
                    key=lambda h: len(self._int_astar(amb.int_node, h) or [0]*999),
                    default=amb.int_node
                )
                new_path = self._int_astar(amb.int_node, best_h)
                if new_path:
                    amb.path = new_path
                    self.log.append("Ambulance rerouted to hospital around flood.")

        # Police cars 
        for p in self.police:
            if not p.path:
                continue
            if not self._path_has_flood(p):
                continue
            target = p.path[-1]
            new_path = self._int_astar(p.int_node, target)
            if new_path:
                p.path = new_path
                self.log.append("Police rerouted around flood.")
            else:
                # Can't reach target – return to depot
                depot_path = self._int_astar(p.int_node, p.depot_int)
                p.path  = depot_path if depot_path else []
                p.state = 0
                self.log.append("Police FLOOD-BLOCKED: returning to depot.")

    def _is_flood_stuck(self, entity):
        """Return True if the entity is halted because its next planned
        road segment is flooded AND there is no flood-free path to its
        target from its current intersection."""
        if not self.flood_int_edges:
            return False
        # Check if forward motion is blocked by a flood
        forward_blocked = False
        if entity.path:
            next_seg = tuple(sorted((entity.int_node, entity.path[0])))
            forward_blocked = next_seg in self.flood_int_edges
        elif not entity.moving:
            forward_blocked = True  # No path at all → truly stuck
        if not forward_blocked:
            return False
        # For ambulances: confirm no flood-free route to the emergency
        target_emergency = getattr(entity, 'target_emergency', None)
        if target_emergency is None:
            return forward_blocked  # Police/generic: blocked = stuck
        r, c = self.grid.pos(target_emergency)
        corners = [
            self.grid.int_idx(r, c), self.grid.int_idx(r, c+1),
            self.grid.int_idx(r+1, c), self.grid.int_idx(r+1, c+1)
        ]
        for ci in corners:
            if self._int_astar(entity.int_node, ci) is not None:
                return False  # A detour exists – not truly stuck
        return True

    def _dispatch_ambulance(self, target_node):
        """Try to dispatch an idle ambulance to target_node.
        Skips emergencies that are completely unreachable due to flooding."""
        # Check if already handled by a responding/treating ambulance
        for amb in self.ambulances:
            if amb.target_emergency == target_node and amb.state in [1, 2, 3]:
                return False

        r, c = self.grid.pos(target_node)

        # Exact house pixel center (for tie-breaking by Euclidean distance)
        hx = self.ox + c*self.tile + self.tile/2
        hy = self.oy + r*self.tile + self.tile/2

        # All 4 intersection corners adjacent to the target building
        corners = [
            self.grid.int_idx(r,   c),   self.grid.int_idx(r,   c+1),
            self.grid.int_idx(r+1, c),   self.grid.int_idx(r+1, c+1)
        ]

        best_amb  = None
        min_dist  = 999999
        best_path = None

        for amb in self.ambulances:
            # Flush any pending log messages from the ambulance
            if hasattr(amb, 'log_msg') and amb.log_msg:
                self.log.append(amb.log_msg)
                amb.log_msg = None

            if amb.state != 0:  # Only idle ambulances can be dispatched
                continue

            for ci in corners:
                # _int_astar already skips flooded edges, so any returned
                # path is guaranteed to be flood-free.
                path = self._int_astar(amb.int_node, ci)
                if path is not None:
                    dist = len(path) * self.tile + math.hypot(amb.px - hx, amb.py - hy)
                    if dist < min_dist:
                        min_dist  = dist
                        best_amb  = amb
                        best_path = path

        if best_amb:
            best_amb.state            = 1  # Responding
            best_amb.path             = best_path
            best_amb.target_emergency = target_node
            self.log.append(f"Ambulance dispatched to {self.grid.pos(target_node)}")
            return True

        # No idle ambulance could reach the emergency – check if it's
        # because every route is flooded (so we should log a warning).
        if self.flood_int_edges:
            all_blocked = True
            for amb in self.ambulances:
                if amb.state == 0:
                    for ci in corners:
                        if self._int_astar(amb.int_node, ci) is not None:
                            all_blocked = False
                            break
                if not all_blocked:
                    break
            if all_blocked and any(a.state == 0 for a in self.ambulances):
                self.log.append(
                    f"WARNING: {self.grid.pos(target_node)} UNREACHABLE – "
                    f"all routes blocked by flooding!"
                )
        return False

    def draw(self):
        self.screen.fill((30, 50, 30)) # Lush forest/green bg
        
        # 1. Draw Buildings & Crime Heatmap
        for i in range(self.grid.node_count):
            r, c = self.grid.pos(i)
            tx, ty = self.ox + c * self.tile, self.oy + r * self.tile
            
            # Base grass for all tiles
            pygame.draw.rect(self.screen, (45, 95, 45), (tx, ty, self.tile, self.tile))

            # Crime Heatmap Overlay (Very light highlight)
            risk = self.gs.risk_map.get(i, 0)
            if risk > 0:
                # Very subtle light red/orange tint
                overlay_color = (255, 180, 50, 30) if risk == 1 else (255, 100, 100, 50)
                s = pygame.Surface((self.tile, self.tile), pygame.SRCALPHA)
                s.fill(overlay_color)
                self.screen.blit(s, (tx, ty))

            nt = self.grid.node_type[i]            
            spr = SPR.get_tile(nt, self.tile)
            self.screen.blit(spr, (tx, ty))

        # 2. Draw Roads (clean asphalt, flood highlight only)
        hw = max(8, self.tile // 6)
        # Pre-compute flooded int-edges for fast lookup
        flooded_int_edges = set()
        for (eu, ev) in self.floods:
            flooded_int_edges.add(tuple(sorted(self.grid.get_road_int_pair(eu, ev))))

        drawn_edges = set()
        for i1, neighbors in self.int_adj.items():
            r1, c1 = self.grid.int_pos(i1)
            x1, y1 = self.ox + c1*self.tile, self.oy + r1*self.tile
            for i2 in neighbors:
                ekey = tuple(sorted((i1, i2)))
                if ekey in drawn_edges:
                    continue
                drawn_edges.add(ekey)

                r2, c2 = self.grid.int_pos(i2)
                x2, y2 = self.ox + c2*self.tile, self.oy + r2*self.tile
                
                color = (50, 50, 60)  # Clean Asphalt
                if ekey in flooded_int_edges:
                    color = (40, 100, 255)  # Flood blue
                
                pygame.draw.line(self.screen, color, (x1, y1), (x2, y2), hw)

        # 3. Highlight Robbery & Threat Assessment Zone
        if self.active_robbery:
            node, _ = self.active_robbery
            r, c = self.grid.pos(node)
            cx, cy = self.ox + c*self.tile + self.tile//2, self.oy + r*self.tile + self.tile//2
            
            # Dynamic Threat Assessment Circle
            radius = int(self.tile * 4 * (1.0 + 0.1 * math.sin(time.time() * 5)))
            threat_surface = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            pygame.draw.circle(threat_surface, (255, 50, 50, 40), (radius, radius), radius)
            pygame.draw.circle(threat_surface, (255, 50, 50, 80), (radius, radius), radius, 2)
            self.screen.blit(threat_surface, (cx - radius, cy - radius))

            # Robbery block highlight
            rect = pygame.Rect(self.ox + c*self.tile, self.oy + r*self.tile, self.tile, self.tile)
            s = pygame.Surface((self.tile, self.tile), pygame.SRCALPHA)
            s.fill((255, 0, 0, 150))
            self.screen.blit(s, rect.topleft)

        # 4. Draw Emergencies (High Visibility!)
        for node in self.emergencies:
            r, c = self.grid.pos(node)
            center = (self.ox + c*self.tile + self.tile//2, self.oy + r*self.tile + self.tile//2)
            
            # Huge solid pulsing circle (can't be missed)
            s1 = int(self.tile * (0.8 + 0.2 * math.sin(time.time()*10)))
            pygame.draw.circle(self.screen, (255, 30, 30), center, s1//2)
            
            # Bright white inner dot
            pygame.draw.circle(self.screen, (255, 255, 255), center, self.tile//6)

        # 5. Draw Entities
        car_sz = max(12, self.tile // 3)
        car_spr = SPR.get_car(car_sz)
        for car in self.cars:
            self.screen.blit(car_spr, (car.px - car_sz//2, car.py - car_sz//2))
        
        for p in self.police:
            sz = self.tile // 2.5
            self.screen.blit(SPR.get_police(sz), (p.px - sz//2, p.py - sz//2))
            if p.state == 1: # Responding siren
                sc = (255, 0, 0) if int(p.siren_t * 10) % 2 == 0 else (0, 0, 255)
                pygame.draw.circle(self.screen, sc, (p.px, p.py - sz//2 - 4), 3)

        for amb in self.ambulances:
            # Tactical Response Line
            if amb.state == 1 and amb.target_emergency is not None:
                tr, tc = self.grid.pos(amb.target_emergency)
                tx, ty = self.ox + tc*self.tile + self.tile//2, self.oy + tr*self.tile + self.tile//2
                pygame.draw.line(self.screen, (255, 50, 50, 150), (amb.px, amb.py), (tx, ty), 4)

            sz = self.tile // 2
            self.screen.blit(SPR.get_ambulance(sz), (amb.px - sz//2, amb.py - sz//2))
            
            # Simple solid color circle logic based on state
            # State != 0 means responding, treating, transporting, or dropping off
            if amb.state != 0:
                pygame.draw.circle(self.screen, (255, 0, 0), (amb.px, amb.py - sz//2 - 5), 4)
            else:
                pygame.draw.circle(self.screen, (255, 255, 255), (amb.px, amb.py - sz//2 - 5), 4)


        # 6. Night/Ambient Overlay
        amb_ov = self._get_ambient_color()
        if amb_ov[3] > 0:
            overlay = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
            overlay.fill(amb_ov)
            self.screen.blit(overlay, (0, 0))

        # 7. Rain effect
        if self.is_raining:
            for d in self.rain_drops:
                pygame.draw.line(self.screen, (150, 170, 220, 150), (d.x, d.y), (d.x, d.y + d.len), 1)

        # 8. Sidebar
        sx = self.W - self.sidebar_w
        pygame.draw.rect(self.screen, (15, 20, 35), (sx, 0, self.sidebar_w, self.H))
        draw_mario_text(self.screen, "Built by Bob the Builder", sx + 20, 15, size=10, color=PRIMARY)
        draw_mario_text(self.screen, "Protected by Punjab Police", sx + 20, 40, size=8, color=(150,180,255))
        draw_text(self.screen, f"Day: {self.current_day} / {self.duration_days}", sx + 20, 75, color=WHITE)
        draw_text(self.screen, f"Status: {len(self.ambulances)} Ambulances Online", sx + 20, 100, size=14, color=(150, 255, 150))

        # LEGEND 
        legend_y = 130
        # Divider line
        pygame.draw.line(self.screen, (60, 70, 100), (sx + 14, legend_y), (sx + self.sidebar_w - 14, legend_y), 1)
        legend_y += 6
        draw_text(self.screen, "LEGEND", sx + 20, legend_y, size=14, color=ACCENT, bold=True)
        legend_y += 20

        icon_sz = 16  # size of each legend icon
        row_h = 20    # vertical spacing between rows
        icon_x = sx + 20
        label_x = sx + 42

        # Helper: draw a small sprite icon at given position
        def _legend_icon(x, y, sprite_surf):
            self.screen.blit(pygame.transform.smoothscale(sprite_surf, (icon_sz, icon_sz)),
                             (x, y))

        # Building Zones (two-column layout) 
        draw_text(self.screen, "Building Zones", sx + 20, legend_y, size=12, color=ACCENT, bold=True)
        legend_y += 18

        zone_types = [RESIDENTIAL, HOSPITAL, SCHOOL, INDUSTRIAL,
                      POWER_PLANT, AMBULANCE_DEPOT, POLICE_STATION]
        col1_x = sx + 20
        col2_x = sx + self.sidebar_w // 2 + 8
        col1_label_x = col1_x + icon_sz + 4
        col2_label_x = col2_x + icon_sz + 4

        for i in range(0, len(zone_types), 2):
            # Column 1
            zt1 = zone_types[i]
            _legend_icon(col1_x, legend_y, SPR.get_tile(zt1, icon_sz))
            draw_text(self.screen, TYPE_NAMES[zt1], col1_label_x, legend_y + 1, size=10, color=WHITE)
            # Column 2 (if exists)
            if i + 1 < len(zone_types):
                zt2 = zone_types[i + 1]
                _legend_icon(col2_x, legend_y, SPR.get_tile(zt2, icon_sz))
                draw_text(self.screen, TYPE_NAMES[zt2], col2_label_x, legend_y + 1, size=10, color=WHITE)
            legend_y += row_h

        legend_y += 4
        # Thin separator
        pygame.draw.line(self.screen, (40, 50, 80), (sx + 20, legend_y), (sx + self.sidebar_w - 20, legend_y), 1)
        legend_y += 6

        # Dynamic Entities 
        draw_text(self.screen, "Dynamic Entities", sx + 20, legend_y, size=12, color=ACCENT, bold=True)
        legend_y += 18

        # 1. Ambulance (Idle)
        _legend_icon(icon_x, legend_y, SPR.get_ambulance(icon_sz))
        pygame.draw.circle(self.screen, (255, 255, 255), (icon_x + icon_sz + 4, legend_y + icon_sz // 2), 3)
        draw_text(self.screen, "Ambulance (Idle)", label_x + 8, legend_y + 1, size=11, color=(200, 220, 255))
        legend_y += row_h

        # 2. Ambulance (Responding)
        _legend_icon(icon_x, legend_y, SPR.get_ambulance(icon_sz))
        pygame.draw.circle(self.screen, (255, 0, 0), (icon_x + icon_sz + 4, legend_y + icon_sz // 2), 3)
        draw_text(self.screen, "Ambulance (Active)", label_x + 8, legend_y + 1, size=11, color=(255, 150, 150))
        legend_y += row_h

        # 3. Police Car (Patrol)
        _legend_icon(icon_x, legend_y, SPR.get_police(icon_sz))
        draw_text(self.screen, "Police (Patrol)", label_x, legend_y + 1, size=11, color=(200, 220, 255))
        legend_y += row_h

        # 4. Police Car (Responding)
        siren_color = (255, 0, 0) if int(self.day_time * 10) % 2 == 0 else (0, 0, 255)
        pygame.draw.circle(self.screen, siren_color, (icon_x + icon_sz // 2, legend_y), 3)
        _legend_icon(icon_x, legend_y, SPR.get_police(icon_sz))
        draw_text(self.screen, "Police (Responding)", label_x, legend_y + 1, size=11, color=(255, 180, 100))
        legend_y += row_h

        # 5. Civilian Car
        _legend_icon(icon_x, legend_y, SPR.get_car(icon_sz))
        draw_text(self.screen, "Civilian Car", label_x, legend_y + 1, size=11, color=(255, 230, 130))
        legend_y += row_h

        # 6. Medical Emergency (pulsing red dot)
        pulse = int(8 + 3 * math.sin(self.day_time * 10))
        pygame.draw.circle(self.screen, (255, 30, 30), (icon_x + icon_sz // 2, legend_y + icon_sz // 2), pulse // 2)
        pygame.draw.circle(self.screen, (255, 255, 255), (icon_x + icon_sz // 2, legend_y + icon_sz // 2), 2)
        draw_text(self.screen, "Medical Emergency", label_x, legend_y + 1, size=11, color=(255, 100, 100))
        legend_y += row_h

        # 7. Robbery
        rob_s = pygame.Surface((icon_sz, icon_sz), pygame.SRCALPHA)
        rob_s.fill((255, 0, 0, 120))
        pygame.draw.rect(rob_s, (255, 80, 80), (0, 0, icon_sz, icon_sz), width=1)
        self.screen.blit(rob_s, (icon_x, legend_y))
        draw_text(self.screen, "Robbery Zone", label_x, legend_y + 1, size=11, color=(255, 120, 120))
        legend_y += row_h

        # 8. Flooded Road
        pygame.draw.line(self.screen, (40, 100, 255), (icon_x, legend_y + icon_sz // 2),
                         (icon_x + icon_sz, legend_y + icon_sz // 2), 4)
        draw_text(self.screen, "Flooded Road", label_x, legend_y + 1, size=11, color=(100, 180, 255))
        legend_y += row_h

        # 9. Rain
        for i in range(3):
            rx = icon_x + 3 + i * 6
            pygame.draw.line(self.screen, (150, 170, 220), (rx, legend_y + 2), (rx, legend_y + icon_sz - 4), 1)
        draw_text(self.screen, "Rain", label_x, legend_y + 1, size=11, color=(150, 170, 220))
        legend_y += row_h

        # 10. Crime risk heatmap (medium)
        hr_s = pygame.Surface((icon_sz, icon_sz), pygame.SRCALPHA)
        hr_s.fill((255, 180, 50, 80))
        self.screen.blit(hr_s, (icon_x, legend_y))
        draw_text(self.screen, "Med-Risk Zone", label_x, legend_y + 1, size=11, color=(255, 200, 100))
        legend_y += row_h

        # 11. Crime risk heatmap (high)
        hr_s2 = pygame.Surface((icon_sz, icon_sz), pygame.SRCALPHA)
        hr_s2.fill((255, 100, 100, 120))
        self.screen.blit(hr_s2, (icon_x, legend_y))
        draw_text(self.screen, "High-Risk Zone", label_x, legend_y + 1, size=11, color=(255, 130, 130))
        legend_y += row_h + 4

        # Divider before log
        pygame.draw.line(self.screen, (60, 70, 100), (sx + 14, legend_y), (sx + self.sidebar_w - 14, legend_y), 1)
        legend_y += 6

        # Log
        ly = legend_y
        max_log_lines = max(2, (self.H - ly - 60) // 20)
        for msg in self.log[-max_log_lines:]:
            draw_text(self.screen, f"> {msg}", self.W - self.sidebar_w + 20, ly, size=12, color=(180, 180, 200))
            ly += 20
            
        self.back_btn.draw(self.screen)

def run(screen, clock, global_state):
    """Main simulation entry point."""
    if not global_state.built:
        rows, cols, days = setup_simulation(screen, clock)
        
        # Show loading screen
        screen.fill((15, 25, 45))
        draw_text(screen, "Generating City Intelligence...", screen.get_width()//2, screen.get_height()//2, color=WHITE, center=True)
        pygame.display.flip()
        
        auto_build_city(rows, cols, global_state)
    else:
        # If city already built, just ask for duration
        W, H = screen.get_width(), screen.get_height()
        days_sp = Spinner(W//2 - 130, H//2 - 20, "Days", 1, 1, 10, w=260)
        start = Button((W//2 - 130, H//2 + 50, 260, 44), "Launch →", color=(40, 100, 150))
        
        waiting = True
        while waiting:
            clock.tick(FPS)
            mouse = pygame.mouse.get_pos()
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT: pygame.quit(); sys.exit()
                if ev.type == pygame.MOUSEBUTTONDOWN and start.rect.collidepoint(mouse):
                    waiting = False
                days_sp.handle(ev)
            
            screen.fill((15, 25, 45))
            draw_text(screen, "City Ready. Set Duration:", W//2, H//2 - 80, color=PRIMARY, center=True)
            days_sp.draw(screen)
            start.draw(screen)
            pygame.display.flip()
        days = days_sp.value

    sim = Simulation(screen, clock, global_state, days)
    while sim.running:
        dt = clock.tick(FPS) / 1000.0
        mouse = pygame.mouse.get_pos()
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT: pygame.quit(); sys.exit()
            if ev.type == pygame.MOUSEBUTTONDOWN:
                if sim.back_btn.rect.collidepoint(mouse):
                    sim.running = False
            # handle zoom/pan etc if needed
        
        sim.update(dt)
        sim.draw()
        pygame.display.flip()

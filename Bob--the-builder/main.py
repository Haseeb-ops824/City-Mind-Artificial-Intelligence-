import pygame
import sys
import math
import os
import random

# Init 
os.chdir(os.path.dirname(os.path.abspath(__file__)))
pygame.init()
WIDTH, HEIGHT = 1200, 750
FPS = 60
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Bob the Builder – City Simulator & Planner")
clock = pygame.time.Clock()

# Global shared state between Build and Simulate 
class GlobalState:
    def __init__(self):
        self.reset()
    def reset(self):
        self.grid = None
        self.road_edges = set()
        self.ambulance_nodes = []
        self.police_nodes = []
        self.risk_map = {}
        self.rows = 0
        self.cols = 0
        self.built = False

global_state = GlobalState()

# Colors 
WHITE       = (255, 255, 255)
BLACK       = (0,   0,   0)
PRIMARY     = (242, 166,  90)
SECONDARY   = (119, 203, 185)
HOVER_COLOR = (255, 200, 120)
DUST_COLORS = [(200,190,170),(180,170,155),(160,155,140),(140,130,120)]
SPLASH_BG   = (14, 28, 75)   # deep construction-site blue

# Helpers: make a surface transparent on white bg 
def remove_white_bg(surf, threshold=40):
    """Convert near-white pixels to transparent."""
    surf = surf.convert_alpha()
    arr = pygame.surfarray.pixels3d(surf)
    alpha = pygame.surfarray.pixels_alpha(surf)
    mask = (arr[:,:,0].astype(int) > 255-threshold) & \
           (arr[:,:,1].astype(int) > 255-threshold) & \
           (arr[:,:,2].astype(int) > 255-threshold)
    alpha[mask] = 0
    del arr, alpha
    return surf

# Font loader 
def load_mario_font(size):
    for p in ["assets/fonts/SuperMario256.ttf","assets/SuperMario256.ttf",
              "fonts/SuperMario256.ttf","SuperMario256.ttf"]:
        if os.path.isfile(p):
            try: return pygame.font.Font(p, size)
            except: pass
    return pygame.font.SysFont("arial", size, bold=True)

def load_ui_font(size, bold=True):
    try:
        return pygame.font.SysFont("segoeui", size, bold=bold)
    except:
        return pygame.font.SysFont("arial", size, bold=bold)

title_font = load_mario_font(46)
card_font  = load_ui_font(20)

# Load shared assets 
try:
    bg_img  = pygame.image.load("assets/bg.png").convert()
    bg_img  = pygame.transform.scale(bg_img, (WIDTH, HEIGHT))
    sim_img = pygame.image.load("assets/simulate.png").convert_alpha()
    bld_img = pygame.image.load("assets/build.png").convert_alpha()
except Exception as e:
    print(f"ERROR loading menu assets: {e}")
    sys.exit(1)


# PARTICLE

class Particle:
    def __init__(self, x, y):
        self.x  = float(x)
        self.y  = float(y)
        self.vx = random.uniform(-4, 4)
        self.vy = random.uniform(-7, -2)
        self.life = random.uniform(0.6, 1.2)
        self.max_life = self.life
        self.color = random.choice(DUST_COLORS)
        self.size  = random.randint(3, 8)
        self.angle = random.uniform(0, 360)
        self.spin  = random.uniform(-5, 5)

    def update(self, dt):
        self.vx *= 0.97
        self.vy += 9 * dt          # gravity
        self.x  += self.vx
        self.y  += self.vy
        self.life -= dt
        self.angle += self.spin
        return self.life > 0

    def draw(self, surf):
        ratio = max(0, self.life / self.max_life)
        alpha = int(ratio * 220)
        sz    = max(1, int(self.size * ratio))
        s = pygame.Surface((sz*2, sz*2), pygame.SRCALPHA)
        pygame.draw.circle(s, (*self.color, alpha), (sz, sz), sz)
        surf.blit(s, (self.x - sz, self.y - sz))


# ROCK PIECE  – a single rock that animates sliding/flying off

class RockPiece:
    def __init__(self, img, x, y, scale=1.0):
        w = int(img.get_width()  * scale)
        h = int(img.get_height() * scale)
        self.img  = pygame.transform.smoothscale(img, (w, h))
        self.img  = remove_white_bg(self.img)
        self.x    = float(x)
        self.y    = float(y)
        self.vx   = random.uniform(-6, 6)
        self.vy   = random.uniform(-4, -1)
        self.spin = random.uniform(-4, 4)
        self.angle= 0.0
        self.alpha= 255
        self.alive= True

    def update(self, dt):
        self.vx *= 0.96
        self.vy += 18 * dt
        self.x  += self.vx
        self.y  += self.vy
        self.angle += self.spin
        self.alpha = max(0, self.alpha - 220 * dt)
        if self.alpha <= 0:
            self.alive = False

    def draw(self, surf):
        rot = pygame.transform.rotate(self.img, self.angle)
        rot.set_alpha(int(self.alpha))
        r = rot.get_rect(center=(int(self.x), int(self.y)))
        surf.blit(rot, r)


# WORKER

class Worker:
    def __init__(self, img, x, y, size=140, flip=False):
        w = size
        h = int(img.get_height() * w / img.get_width())
        img_scaled = pygame.transform.smoothscale(img, (w, h))
        if flip:
            img_scaled = pygame.transform.flip(img_scaled, True, False)
        self.img   = remove_white_bg(img_scaled)
        self.x     = float(x)
        self.y     = float(y)
        self.t     = random.uniform(0, math.pi * 2)  # shake phase offset
        self.shake_x = 0.0
        self.shake_y = 0.0

    def update(self, dt):
        self.t += dt * 18          # hammering frequency
        self.shake_x = math.sin(self.t * 1.3) * 2
        self.shake_y = abs(math.sin(self.t)) * 5   # bob up/down

    def draw(self, surf):
        sx = int(self.x + self.shake_x)
        sy = int(self.y - self.shake_y)
        surf.blit(self.img, (sx, sy))

# (Crane class removed)


# MENU CARD

class Card:
    def __init__(self, x, y, image, text):
        self.rect    = pygame.Rect(x, y, 370, 310)
        self.image   = pygame.transform.smoothscale(image, (350, 210))
        self.text    = text
        self.hovered = False

    def draw(self, surface, t):
        offset_y     = -18 if self.hovered else math.sin(t * 3) * 6
        border_color = HOVER_COLOR if self.hovered else PRIMARY
        card_rect    = self.rect.move(0, offset_y)

        # glass bg
        card_bg = pygame.Surface((370, 310), pygame.SRCALPHA)
        pygame.draw.rect(card_bg, (15, 18, 40, 210), (0, 0, 370, 310), border_radius=14)
        surface.blit(card_bg, card_rect.topleft)

        # border glow
        glow = pygame.Surface((370+12, 310+12), pygame.SRCALPHA)
        pygame.draw.rect(glow, (*border_color, 60), (0,0,382,322), border_radius=18)
        surface.blit(glow, (card_rect.x-6, card_rect.y-6))
        pygame.draw.rect(surface, border_color, card_rect, width=5, border_radius=14)

        # image
        img_rect = self.image.get_rect(midtop=(card_rect.centerx, card_rect.top + 12))
        pygame.draw.rect(surface, WHITE, img_rect.inflate(4, 4), width=2)
        surface.blit(self.image, img_rect)

        # label
        label = card_font.render(self.text, True, WHITE)
        lr    = label.get_rect(midbottom=(card_rect.centerx, card_rect.bottom - 18))
        # label shadow
        sh = card_font.render(self.text, True, (0,0,0))
        surface.blit(sh, lr.move(2,2))
        surface.blit(label, lr)

    def update(self, mouse_pos):
        self.hovered = self.rect.collidepoint(mouse_pos)


# MAIN

def main():
    # Load splash assets 
    try:
        raw_logo   = pygame.image.load("assets/logo.png").convert_alpha()
        raw_hammer = pygame.image.load("assets/worker hammer.jpg").convert()
        raw_drill  = pygame.image.load("assets/workerdrill.jpg").convert()
        raw_down   = pygame.image.load("assets/worker drilling down.jpg").convert()
        raw_rock0  = pygame.image.load("assets/rock0.jpg").convert()
        raw_rock01 = pygame.image.load("assets/rock01.jpg").convert()
        raw_rock1  = pygame.image.load("assets/rock1.jpg").convert()
        raw_rock11 = pygame.image.load("assets/rock11.jpg").convert()
    except Exception as e:
        print(f"ERROR loading splash assets: {e}")
        sys.exit(1)

    # Logo: place center-screen, nice size 
    LOGO_TARGET_W = 420             # desired display width
    logo_scale = LOGO_TARGET_W / raw_logo.get_width()
    logo_w = LOGO_TARGET_W
    logo_h = int(raw_logo.get_height() * logo_scale)
    logo_surf = pygame.transform.smoothscale(raw_logo, (logo_w, logo_h))
    logo_surf = remove_white_bg(logo_surf)

    LOGO_CX = WIDTH  // 2
    LOGO_CY = HEIGHT // 2 + 10
    logo_rect = logo_surf.get_rect(center=(LOGO_CX, LOGO_CY))

    # logo float-up during lift
    logo_lift_y  = float(logo_rect.y)
    logo_lift_vy = 0.0
    logo_alpha   = 255

    # Rocks covering the logo 
    # Phase 0 rocks (big group covering logo) – removed one by one
    # Phase 1 rocks (smaller debris) – removed afterwards
    def make_rock(raw, x, y, scale):
        return RockPiece(raw, x, y, scale)

    # Positions arranged to cover the logo area well
    phase0_def = [
        (raw_rock0,  LOGO_CX - 160, LOGO_CY - 40,  0.38),
        (raw_rock01, LOGO_CX + 30,  LOGO_CY - 60,  0.30),
        (raw_rock0,  LOGO_CX - 20,  LOGO_CY + 50,  0.28),
        (raw_rock01, LOGO_CX + 150, LOGO_CY + 10,  0.26),
        (raw_rock0,  LOGO_CX - 100, LOGO_CY + 80,  0.22),
        (raw_rock01, LOGO_CX + 80,  LOGO_CY + 70,  0.20),
    ]
    phase1_def = [
        (raw_rock1,  LOGO_CX - 90,  LOGO_CY - 10,  0.24),
        (raw_rock11, LOGO_CX + 60,  LOGO_CY - 80,  0.20),
        (raw_rock1,  LOGO_CX + 160, LOGO_CY + 50,  0.18),
        (raw_rock11, LOGO_CX - 170, LOGO_CY + 40,  0.22),
    ]

    # static display rocks (before they are chipped away)
    static_rocks0 = []
    for (raw, x, y, sc) in phase0_def:
        img = pygame.transform.smoothscale(
            remove_white_bg(raw.convert_alpha()),
            (int(raw.get_width()*sc), int(raw.get_height()*sc))
        )
        static_rocks0.append((img, x - img.get_width()//2, y - img.get_height()//2))

    static_rocks1 = []
    for (raw, x, y, sc) in phase1_def:
        img = pygame.transform.smoothscale(
            remove_white_bg(raw.convert_alpha()),
            (int(raw.get_width()*sc), int(raw.get_height()*sc))
        )
        static_rocks1.append((img, x - img.get_width()//2, y - img.get_height()//2))

    flying_rocks = []           # RockPiece objects in flight

    # Workers – all face centre; hammer left→flip, drill right→already flipped 
    workers = [
        Worker(raw_hammer, LOGO_CX - 310, LOGO_CY + logo_h//2 - 105, size=90,  flip=True),
        Worker(raw_drill,  LOGO_CX + 205, LOGO_CY + logo_h//2 - 85,  size=80,  flip=True),
        Worker(raw_down,   LOGO_CX - 45,  LOGO_CY + logo_h//2 - 65,  size=75,  flip=False),
    ]

    # Particles 
    particles = []    # no ground strip needed – full blue bg

    # Phase / timing 
    #  0: workers chisel phase0 rocks
    #  1: workers chisel phase1 rocks
    #  2: logo scale-up reveal + flash → menu
    phase          = 0
    phase_timer    = 0.0
    PHASE0_DUR     = 3.5     # seconds of chiseling big rocks
    PHASE1_DUR     = 2.5     # seconds of chiseling small debris
    REVEAL_DUR     = 1.4     # logo scales up
    FLASH_DUR      = 0.5

    # rock removal schedule
    p0_removed = 0
    p1_removed = 0
    p0_remove_interval = PHASE0_DUR / len(static_rocks0)
    p1_remove_interval = PHASE1_DUR / len(static_rocks1)

    # revealed logo (bigger)
    LOGO_REVEAL_W = 560
    logo_reveal_scale = LOGO_REVEAL_W / raw_logo.get_width()
    logo_reveal_surf = pygame.transform.smoothscale(
        raw_logo,
        (LOGO_REVEAL_W, int(raw_logo.get_height() * logo_reveal_scale))
    )
    logo_reveal_surf = remove_white_bg(logo_reveal_surf)
    logo_reveal_rect = logo_reveal_surf.get_rect(center=(LOGO_CX, LOGO_CY - 20))

    flash_alpha = 0

    # State machine 
    STATE_SPLASH = 0
    STATE_MENU   = 1
    state        = STATE_SPLASH

    # Menu cards 
    gap         = 60
    total_w     = 370 * 2 + gap
    sx          = (WIDTH - total_w) // 2
    sim_card    = Card(sx,           260, sim_img, "Simulate")
    bld_card    = Card(sx + 370+gap, 260, bld_img, "Build City")
    TITLE_Y     = 105

    t = 0.0
    running = True

    while running:
        dt   = min(clock.tick(FPS) / 1000.0, 0.05)
        t   += dt
        mouse = pygame.mouse.get_pos()

        # Events 
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            if state == STATE_MENU and ev.type == pygame.MOUSEBUTTONDOWN:
                if sim_card.hovered:
                    from build_city.simulate_city import run as sim_run
                    sim_run(screen, clock, global_state)
                elif bld_card.hovered:
                    from build_city.build_city import run as bc_run
                    bc_run(screen, clock, global_state)

        
        #  SPLASH UPDATE
        
        if state == STATE_SPLASH:
            phase_timer += dt

            # update workers (always animate during phases 0+1)
            if phase < 2:
                for w in workers:
                    w.update(dt)
                # worker-side particles
                if random.random() < 0.35:
                    wx = workers[int(t*3) % len(workers)]
                    particles.append(Particle(
                        wx.x + 70 + random.uniform(-30, 30),
                        wx.y + 40 + random.uniform(-10, 10)
                    ))

            # update flying rock debris
            flying_rocks = [r for r in flying_rocks if r.alive]
            for r in flying_rocks:
                r.update(dt)

            # update particles
            particles = [p for p in particles if p.update(dt)]

            # Phase 0: chisel big rocks 
            if phase == 0:
                idx_to_remove = int(phase_timer / p0_remove_interval)
                while p0_removed < min(idx_to_remove, len(static_rocks0)):
                    img_r, rx, ry = static_rocks0[p0_removed]
                    cx = rx + img_r.get_width()  // 2
                    cy = ry + img_r.get_height() // 2
                    for _ in range(8):
                        flying_rocks.append(
                            RockPiece(raw_rock0, cx, cy,
                                      scale=random.uniform(0.06, 0.12))
                        )
                    p0_removed += 1

                if phase_timer >= PHASE0_DUR:
                    phase = 1
                    phase_timer = 0.0

            # Phase 1: chisel small debris 
            elif phase == 1:
                idx_to_remove = int(phase_timer / p1_remove_interval)
                while p1_removed < min(idx_to_remove, len(static_rocks1)):
                    img_r, rx, ry = static_rocks1[p1_removed]
                    cx = rx + img_r.get_width()  // 2
                    cy = ry + img_r.get_height() // 2
                    for _ in range(6):
                        flying_rocks.append(
                            RockPiece(raw_rock1, cx, cy,
                                      scale=random.uniform(0.04, 0.09))
                        )
                    p1_removed += 1

                if phase_timer >= PHASE1_DUR:
                    phase = 2
                    phase_timer = 0.0

            # Phase 2: logo scales up then flash → menu 
            elif phase == 2:
                progress = min(phase_timer / REVEAL_DUR, 1.0)
                # smooth ease-out
                ease = 1 - (1 - progress) ** 3
                # interpolate size from small to big
                cur_w = int(logo_w + (LOGO_REVEAL_W - logo_w) * ease)
                cur_h = int(logo_h + (logo_reveal_rect.height - logo_h) * ease)
                cur_surf = pygame.transform.smoothscale(logo_surf, (cur_w, cur_h))
                cur_surf = remove_white_bg(cur_surf)
                # store for drawing
                _reveal_surf = cur_surf
                _reveal_rect = cur_surf.get_rect(center=(LOGO_CX, LOGO_CY - 20))

                if phase_timer >= REVEAL_DUR:
                    flash_alpha = min(255, flash_alpha + int(255 * dt / FLASH_DUR))
                    if flash_alpha >= 255:
                        state = STATE_MENU

            # DRAW SPLASH 
            screen.fill(SPLASH_BG)

            if phase < 2:
                # Small logo hidden under rocks
                screen.blit(logo_surf, logo_rect)

                # Static rocks remaining
                if phase == 0:
                    for i in range(p0_removed, len(static_rocks0)):
                        img_r, rx, ry = static_rocks0[i]
                        screen.blit(img_r, (rx, ry))
                    for img_r, rx, ry in static_rocks1:
                        screen.blit(img_r, (rx, ry))
                elif phase == 1:
                    for i in range(p1_removed, len(static_rocks1)):
                        img_r, rx, ry = static_rocks1[i]
                        screen.blit(img_r, (rx, ry))

                # Flying debris
                for r in flying_rocks:
                    r.draw(screen)

                # Workers
                for w in workers:
                    w.draw(screen)

                # Particles
                for p in particles:
                    p.draw(screen)

            else:
                # Phase 2: draw scaling-up revealed logo
                if '_reveal_surf' in dir():
                    screen.blit(_reveal_surf, _reveal_rect)

            # White flash overlay
            if flash_alpha > 0:
                fl = pygame.Surface((WIDTH, HEIGHT))
                fl.fill(WHITE)
                fl.set_alpha(flash_alpha)
                screen.blit(fl, (0, 0))

        
        #  MENU
        
        elif state == STATE_MENU:
            sim_card.update(mouse)
            bld_card.update(mouse)

            screen.blit(bg_img, (0, 0))
            ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            ov.fill((10, 15, 25, 165))
            screen.blit(ov, (0, 0))

            # Title
            title_surf = title_font.render("Built by Bob the Builder", True, PRIMARY)
            subtitle_surf = card_font.render("Protected by Punjab Police", True, (160,190,255))
            
            tr = title_surf.get_rect(center=(WIDTH // 2, TITLE_Y - 20))
            sr = subtitle_surf.get_rect(center=(WIDTH // 2, TITLE_Y + 35))

            box = tr.union(sr).inflate(60, 34)
            bs  = pygame.Surface((box.w, box.h), pygame.SRCALPHA)
            pygame.draw.rect(bs, (0, 0, 0, 185), bs.get_rect(), border_radius=16)
            pygame.draw.rect(bs, PRIMARY, bs.get_rect(), width=4, border_radius=16)
            screen.blit(bs, box.topleft)

            for dx, dy in [(-3,-3),(3,-3),(-3,3),(3,3),(0,4)]:
                sh = title_font.render("Built by Bob the Builder", True, BLACK)
                screen.blit(sh, tr.move(dx, dy))
                sh2 = card_font.render("Protected by Punjab Police", True, BLACK)
                screen.blit(sh2, sr.move(dx, dy))
            screen.blit(title_surf, tr)
            screen.blit(subtitle_surf, sr)

            sim_card.draw(screen, t)
            bld_card.draw(screen, t)

        pygame.display.flip()

    pygame.quit()
    sys.exit()

if __name__ == "__main__":
    main()
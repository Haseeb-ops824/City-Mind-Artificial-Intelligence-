"""
sprites.py – All sprite rendering for the City Builder.
Uses generated images where available, falls back to programmatic drawing.
"""
import pygame
import os

SPRITE_DIR = os.path.join(os.path.dirname(__file__), '..', 'assets', 'sprites')

_cache = {}

def _load(name, size):
    key = (name, size)
    if key in _cache:
        return _cache[key]
    path = os.path.join(SPRITE_DIR, name + '.png')
    if os.path.exists(path):
        img = pygame.image.load(path).convert_alpha()
        # strip near-white background
        img = _remove_white(img)
        img = pygame.transform.smoothscale(img, (size, size))
    else:
        img = _draw_fallback(name, size)
    _cache[key] = img
    return img

def _remove_white(surf, thresh=40):
    surf = surf.convert_alpha()
    try:
        arr   = pygame.surfarray.pixels3d(surf)
        alpha = pygame.surfarray.pixels_alpha(surf)
        mask = ((255 - arr[:,:,0].astype(int)) < thresh) & \
               ((255 - arr[:,:,1].astype(int)) < thresh) & \
               ((255 - arr[:,:,2].astype(int)) < thresh)
        alpha[mask] = 0
        del arr, alpha
    except Exception:
        pass
    return surf

# Programmatic fallback sprites 

def _draw_fallback(name, size):
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    s.fill((0, 0, 0, 0))
    c = size // 2
    r = size // 2 - 2

    if name == 'residential':
        # Yellow house
        pygame.draw.rect(s, (240, 200, 80), (4, size//2, size-8, size//2 - 4))
        pts = [(4, size//2), (size//2, 4), (size-4, size//2)]
        pygame.draw.polygon(s, (200, 80, 60), pts)
        pygame.draw.rect(s, (120, 80, 40), (size//2 - 5, size-14, 10, 12))

    elif name == 'hospital':
        pygame.draw.rect(s, (220, 230, 255), (4, 4, size-8, size-8))
        pygame.draw.rect(s, (220, 40, 40), (c-4, 10, 8, size-20))
        pygame.draw.rect(s, (220, 40, 40), (10, c-4, size-20, 8))

    elif name == 'school':
        pygame.draw.rect(s, (200, 120, 80), (4, size//3, size-8, size*2//3 - 4))
        pygame.draw.rect(s, (180, 100, 60), (c-6, 4, 12, size//3))
        pygame.draw.rect(s, (255, 220, 0), (c-2, 4, 4, 4))  # bell

    elif name == 'industrial':
        pygame.draw.rect(s, (140, 130, 120), (4, size//3, size-8, size*2//3 - 4))
        pygame.draw.rect(s, (100, 100, 100), (8, 8, 10, size//3))
        pygame.draw.rect(s, (100, 100, 100), (size-18, 12, 10, size//3))
        pygame.draw.circle(s, (180, 180, 180), (13, 8), 5)
        pygame.draw.circle(s, (180, 180, 180), (size-13, 12), 5)

    elif name == 'powerplant':
        pygame.draw.rect(s, (160, 130, 80), (4, size//2, size-8, size//2-4))
        pygame.draw.ellipse(s, (200, 180, 140), (4, 8, (size-12)//2, size//3))
        pygame.draw.ellipse(s, (200, 180, 140), (size//2+2, 8, (size-12)//2, size//3))

    elif name == 'depot':
        pygame.draw.rect(s, (80, 160, 200), (4, 4, size-8, size-8))
        pygame.draw.rect(s, (50, 50, 50), (6, size-20, size//2-8, 16))
        pygame.draw.rect(s, (50, 50, 50), (size//2+2, size-20, size//2-8, 16))

    elif name == 'police_station':
        # Dark Blue building with badge detail
        pygame.draw.rect(s, (40, 60, 180), (4, 4, size-8, size-8), border_radius=4)
        pygame.draw.rect(s, (30, 30, 150), (6, 6, size-12, size-12), border_radius=2)
        # Yellow badge icon
        pygame.draw.circle(s, (255, 220, 0), (size//2, size//2), 6)
        pygame.draw.rect(s, (0, 0, 255), (size-15, 6, 8, 4)) # light bar

    elif name == 'ambulance':
        # UI UX Pro Max Ambulance: White van with depth, windows, and lights
        # Main body with subtle shadow
        pygame.draw.rect(s, (200, 200, 200), (2, 5, size-4, size-8), border_radius=6) # shadow
        pygame.draw.rect(s, (255, 255, 255), (2, 3, size-4, size-8), border_radius=6) # body
        # Windshield
        pygame.draw.rect(s, (60, 100, 150), (4, 6, size-8, size//4), border_radius=2)
        # Red Cross (Iconic)
        cx, cy = size//2, size//2 + 2
        pygame.draw.rect(s, (220, 40, 40), (cx-2, cy-6, 4, 12))
        pygame.draw.rect(s, (220, 40, 40), (cx-6, cy-2, 12, 4))
        # Emergency Lights (Red/Blue)
        pygame.draw.rect(s, (255, 0, 0), (5, 4, size//4, 3), border_radius=1)
        pygame.draw.rect(s, (0, 0, 255), (size - size//4 - 5, 4, size//4, 3), border_radius=1)
        # Wheels
        for wx, wy in [(4, 8), (size-8, 8), (4, size-14), (size-8, size-14)]:
            pygame.draw.rect(s, (30, 30, 30), (wx, wy, 4, 6), border_radius=1)

    elif name == 'road_h':
        # Pro Max Asphalt: Grainy texture + crisp curbs
        pygame.draw.rect(s, (45, 45, 50), (0, size//4-2, size, size//2+4))  # Asphalt base
        # Add grain/noise
        import random
        rng = random.Random(123)
        for _ in range(30):
            gx, gy = rng.randint(0, size-1), rng.randint(size//4, size*3//4)
            pygame.draw.rect(s, (55, 55, 60), (gx, gy, 1, 1))
        # Curbs
        pygame.draw.rect(s, (90, 90, 85), (0, size//4-2, size, 3)) # Top curb
        pygame.draw.rect(s, (90, 90, 85), (0, size//4+size//2, size, 3)) # Bottom curb
        # Dashed line
        dash_w = size // 6
        for dx in range(0, size, dash_w*2):
            pygame.draw.rect(s, (255, 230, 80), (dx, c-1, dash_w, 2))

    elif name == 'road_v':
        pygame.draw.rect(s, (45, 45, 50), (size//4-2, 0, size//2+4, size))
        import random
        rng = random.Random(456)
        for _ in range(30):
            gx, gy = rng.randint(size//4, size*3//4), rng.randint(0, size-1)
            pygame.draw.rect(s, (55, 55, 60), (gx, gy, 1, 1))
        pygame.draw.rect(s, (90, 90, 85), (size//4-2, 0, 3, size))
        pygame.draw.rect(s, (90, 90, 85), (size//4+size//2, 0, 3, size))
        dash_h = size // 6
        for dy in range(0, size, dash_h*2):
            pygame.draw.rect(s, (255, 230, 80), (c-1, dy, 2, dash_h))

    elif name == 'road_x':
        pygame.draw.rect(s, (45, 45, 50), (0, size//4-2, size, size//2+4))
        pygame.draw.rect(s, (45, 45, 50), (size//4-2, 0, size//2+4, size))
        # Crosswalk detail
        for i in range(4):
            off = size//4 + i*(size//8)
            pygame.draw.rect(s, (220, 220, 220, 150), (off, size//4, 2, size//2))

    elif name == 'car':
        # Yellow car — relative to size
        bw, bh = size*3//8, size*5//8  # body width/height
        bx, by = (size - bw)//2, (size - bh)//2
        pygame.draw.rect(s, (255, 220, 40), (bx, by, bw, bh), border_radius=max(2, size//10))
        # Dark windshield
        ww, wh = bw*2//3, bh//4
        wx, wy = bx + (bw - ww)//2, by + bh//6
        pygame.draw.rect(s, (40, 40, 40), (wx, wy, ww, wh))

    elif name == 'police':
        # Black/White police body
        pygame.draw.rect(s, (30, 30, 30), (16, 8, 32, 48), border_radius=5)
        pygame.draw.rect(s, (255, 255, 255), (20, 20, 24, 24)) # Hood/Roof
        # Blue/Red lights
        pygame.draw.rect(s, (0, 0, 255), (20, 12, 12, 4))
        pygame.draw.rect(s, (255, 0, 0), (32, 12, 12, 4))

    elif name == 'civilian':
        # Simple person icon for emergencies
        pygame.draw.circle(s, (255, 200, 150), (c, c-4), 5) # head
        pygame.draw.rect(s, (50, 100, 200), (c-6, c, 12, 10), border_radius=2) # shirt

    elif name == 'flood':
        # Animated water ripple
        pygame.draw.circle(s, (0, 150, 255, 100), (c, c), size//2)
        pygame.draw.circle(s, (0, 200, 255, 150), (c, c), size//3, width=2)

    elif name == 'empty':
        pygame.draw.rect(s, (55, 75, 55), (0, 0, size, size))
        pygame.draw.rect(s, (60, 82, 60), (2, 2, size-4, size-4))

    else:
        # generic purple placeholder
        pygame.draw.rect(s, (150, 80, 180), (4, 4, size-8, size-8))

    return s

# Public API 
from .core.constants import (
    AMBULANCE_DEPOT,
    EMPTY,
    HOSPITAL,
    INDUSTRIAL,
    POLICE_STATION,
    POWER_PLANT,
    RESIDENTIAL,
    SCHOOL,
)

TYPE_TO_SPRITE = {
    EMPTY:          'empty',
    RESIDENTIAL:    'residential',
    HOSPITAL:       'hospital',
    SCHOOL:         'school',
    INDUSTRIAL:     'industrial',
    POWER_PLANT:    'powerplant',
    AMBULANCE_DEPOT:'depot',
    POLICE_STATION: 'police_station',
}

def get_tile(node_type, size):
    return _load(TYPE_TO_SPRITE.get(node_type, 'empty'), size)

def get_ambulance(size):
    return _load('ambulance', size)

def get_car(size):
    return _load('car', size)

def get_police(size):
    return _load('police', size)

def get_road(direction, size):
    """direction: 'h', 'v', 'x'"""
    return _load(f'road_{direction}', size)

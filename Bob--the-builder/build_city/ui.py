"""
ui.py – Shared UI helpers: buttons, panels, text, dialogs.
"""
import pygame

WHITE   = (255, 255, 255)
BLACK   = (0, 0, 0)
PRIMARY = (242, 166, 90)
DARK    = (20, 28, 60)
PANEL   = (28, 38, 80, 210)
ACCENT  = (100, 180, 255)

def load_font(size, bold=False):
    # Use clean, professional system fonts for maximum readability
    try:
        # Prioritize Segoe UI or Arial for a 'normal' look
        f = pygame.font.SysFont("segoeui", size, bold=bold)
        if f: return f
    except Exception:
        pass
    try:
        f = pygame.font.SysFont("arial", size, bold=bold)
        if f: return f
    except Exception:
        pass
    return pygame.font.SysFont("sans-serif", size, bold=bold)

import os
def load_mario_font(size):
    for p in ["assets/fonts/SuperMario256.ttf","assets/SuperMario256.ttf",
              "fonts/SuperMario256.ttf","SuperMario256.ttf",
              "../assets/fonts/SuperMario256.ttf", "../assets/SuperMario256.ttf"]:
        if os.path.isfile(p):
            try: return pygame.font.Font(p, size)
            except: pass
    return pygame.font.SysFont("arial", size, bold=True)

_mario_cache = {}
def mario_font(size):
    if size not in _mario_cache:
        _mario_cache[size] = load_mario_font(size)
    return _mario_cache[size]

_font_cache = {}
def font(size, bold=False):
    key = (size, bold)
    if key not in _font_cache:
        _font_cache[key] = load_font(size, bold)
    return _font_cache[key]

# Drawing helpers 

def draw_panel(surface, rect, color=None, radius=12):
    color = color or PANEL
    s = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    pygame.draw.rect(s, color, s.get_rect(), border_radius=radius)
    surface.blit(s, rect.topleft)

def draw_text(surface, text, x, y, size=20, color=WHITE, center=False, bold=False):
    f = font(size, bold)
    surf = f.render(str(text), True, color)
    r = surf.get_rect()
    if center:
        r.center = (x, y)
    else:
        r.topleft = (x, y)
    surface.blit(surf, r)
    return r

def draw_mario_text(surface, text, x, y, size=20, color=WHITE, center=False):
    f = mario_font(size)
    surf = f.render(str(text), True, color)
    r = surf.get_rect()
    if center:
        r.center = (x, y)
    else:
        r.topleft = (x, y)
    surface.blit(surf, r)
    return r

def text_size(text, size=20, bold=False):
    f = font(size, bold)
    return f.size(str(text))

class Button:
    def __init__(self, rect, label, color=None, text_color=WHITE, font_size=18, radius=8):
        self.rect       = pygame.Rect(rect)
        self.label      = label
        self.color      = color or PRIMARY
        self.text_color = text_color
        self.font_size  = font_size
        self.radius     = radius
        self.hovered    = False
        self.pressed    = False

    def draw(self, surface):
        c = tuple(min(255, v + 20) for v in self.color) if self.hovered else self.color
        if self.pressed:
            c = tuple(max(0, v - 30) for v in c)
        pygame.draw.rect(surface, c, self.rect, border_radius=self.radius)
        pygame.draw.rect(surface, WHITE, self.rect, width=2, border_radius=self.radius)
        draw_text(surface, self.label,
                  self.rect.centerx, self.rect.centery,
                  size=self.font_size, color=self.text_color, center=True)

    def handle(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                return True
        if event.type == pygame.MOUSEBUTTONUP:
            self.pressed = False
        return False

class Spinner:
    """Integer value spinner with larger +/- buttons and clear labels."""
    def __init__(self, x, y, label, value, min_val, max_val, w=220, h=44):
        self.label   = label
        self.value   = value
        self.min_val = min_val
        self.max_val = max_val
        self.rect    = pygame.Rect(x, y, w, h)
        bw = h + 4
        # Multi-character symbols for boldness
        self.btn_minus = Button((x, y, bw, h), "—", font_size=24, radius=10)
        self.btn_plus  = Button((x + w - bw, y, bw, h), "+", font_size=24, radius=10)

    def draw(self, surface):
        # High contrast background
        draw_panel(surface, self.rect, color=(20, 30, 70, 230), radius=12)
        pygame.draw.rect(surface, ACCENT, self.rect, width=1, border_radius=12)
        
        draw_text(surface, self.label,
                  self.rect.left + 58, self.rect.centery - 10,
                  size=15, color=ACCENT, bold=True)
        draw_text(surface, str(self.value),
                  self.rect.centerx + 10, self.rect.centery,
                  size=26, color=WHITE, center=True, bold=True)
        self.btn_minus.draw(surface)
        self.btn_plus.draw(surface)

    def handle(self, event):
        if self.btn_minus.handle(event):
            self.value = max(self.min_val, self.value - 1)
        if self.btn_plus.handle(event):
            self.value = min(self.max_val, self.value + 1)

class MessageBox:
    def __init__(self, screen_w, screen_h, title, lines, color=(20, 40, 100)):
        self.title  = title
        self.lines  = lines
        self.color  = color
        w, h = 600, 60 + len(lines) * 28 + 50
        self.rect   = pygame.Rect((screen_w - w)//2, (screen_h - h)//2, w, h)
        self.btn_ok = Button((self.rect.centerx - 60, self.rect.bottom - 44, 120, 36),
                             "OK", font_size=18)

    def draw(self, surface):
        draw_panel(surface, self.rect, color=(*self.color, 240), radius=14)
        pygame.draw.rect(surface, PRIMARY, self.rect, width=3, border_radius=14)
        draw_text(surface, self.title, self.rect.centerx, self.rect.top + 16,
                  size=20, color=PRIMARY, center=True, bold=True)
        for i, line in enumerate(self.lines):
            draw_text(surface, line, self.rect.left + 16, self.rect.top + 46 + i*28,
                      size=14, color=WHITE)
        self.btn_ok.draw(surface)

    def handle(self, event):
        return self.btn_ok.handle(event)

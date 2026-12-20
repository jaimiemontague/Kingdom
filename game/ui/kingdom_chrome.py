"""Small, cached heraldic symbols and common HUD treatments."""
from functools import lru_cache

import pygame

from game.ui.widgets import TextLabel

INK = (13, 21, 33)
PANEL = (24, 36, 51)
EDGE = (61, 80, 99)
CREAM = (244, 236, 212)
BRASS = (238, 191, 103)
MUTED = (174, 192, 208)
MINT = (119, 224, 183)
CORAL = (255, 130, 108)


@lru_cache(maxsize=24)
def emblem(key):
    """Draw once at double size for crisp diagonals at HUD scale."""
    canvas = pygame.Surface((40, 40), pygame.SRCALPHA)
    def shape(rgb, *points):
        pygame.draw.polygon(canvas, rgb, points)

    if key == "gold":
        pygame.draw.circle(canvas,(166,95,44),(20,22),17)
        pygame.draw.circle(canvas,BRASS,(20,19),16)
        pygame.draw.circle(canvas,(206,131,38),(20,19),12)
        shape((255,232,132),(20,9),(27,19),(20,29),(13,19))
    elif key in ("heroes","hire"):
        shape(MINT,(3,7),(20,2),(37,7),(34,25),(20,38),(6,25))
        shape((29,89,90),(8,10),(20,7),(32,10),(29,23),(20,32),(11,23))
        if key == "hire":
            pygame.draw.rect(canvas,CREAM,(17,10,6,17))
            pygame.draw.rect(canvas,CREAM,(11,16,18,5))
        else:
            shape(CREAM,(20,10),(26,18),(20,27),(14,18))
    elif key in ("enemies","bounty"):
        if key == "bounty":
            pygame.draw.circle(canvas,CORAL,(20,20),14,4)
            pygame.draw.circle(canvas,CREAM,(20,20),5)
            for i in (0,30):
                pygame.draw.rect(canvas,BRASS,(18,i,4,10))
                pygame.draw.rect(canvas,BRASS,(i,18,10,4))
        else:
            shape(CORAL,(2,4),(14,11),(26,11),(38,4),(34,22),(26,35),(14,35),(6,22))
            shape(INK,(8,16),(18,21),(17,25),(11,24))
            shape(INK,(32,16),(22,21),(23,25),(29,24))
    elif key in ("wave","rally"):
        pygame.draw.rect(canvas,BRASS,(6,3,4,35))
        shape((100,189,230) if key=="rally" else BRASS,(10,5),(38,5),(29,15),(38,24),(10,24))
        shape(INK,(18,9),(23,14),(18,20),(13,14))
    elif key == "income":
        pygame.draw.lines(canvas,MINT,False,[(3,31),(15,19),(22,25),(35,9)],5)
        shape(MINT,(20,6),(38,6),(38,23))
    elif key == "stash":
        shape(BRASS,(10,3),(30,3),(25,12),(35,24),(35,32),(28,37),(12,37),(5,32),(5,24),(15,12))
        pygame.draw.rect(canvas,INK,(12,10,16,4))
        pygame.draw.circle(canvas,INK,(20,26),5)
    elif key in ("castle","build"):
        shape(BRASS,(3,5),(10,5),(10,11),(16,11),(16,5),(24,5),(24,11),(30,11),(30,5),(37,5),
              (37,15),(32,19),(35,35),(5,35),(8,19),(3,15))
        pygame.draw.circle(canvas,INK,(20,26),5)
        pygame.draw.rect(canvas,INK,(15,26,10,12))
    return pygame.transform.smoothscale(canvas,(20,20))


def strip(surface, rect, top):
    pygame.draw.rect(surface, INK, rect)
    pygame.draw.rect(surface, PANEL, rect.inflate(0,-6))
    y = rect.bottom-2 if top else rect.y+1
    pygame.draw.line(surface,(155,123,72),(rect.left,y),(rect.right-1,y))


def stronghold(surface, rect, left, state, theme):
    """Use spare widescreen space. Never crowd the money or menu controls."""
    castle = state.get("castle")
    cap = getattr(castle, "max_hp", 0)
    if not cap or rect.right-left < 316:
        return
    hp = min(cap, max(0, getattr(castle, "hp", 0)))
    ratio = hp/cap
    color = MINT
    x = rect.right-310
    y = rect.centery
    surface.blit(emblem("castle"), (x,y-10))
    label = TextLabel.get_surface(theme.font_small, f"Castle   {int(hp)} / {int(cap)}", color)
    surface.blit(label, (x+26,y-14))
    pygame.draw.rect(surface, INK, (x+26,y+4,112,6), border_radius=3)
    if hp:
        pygame.draw.rect(surface, color, (x+26,y+4,max(2,round(112*ratio)),6), border_radius=3)


def status(surface, rect, theme, caption, value, color=CREAM):
    """Fill idle Recall and Memorial slots without changing their hit targets."""
    if rect.width < 68 or rect.height < 38:
        return
    head = TextLabel.get_surface(theme.font_small, caption, MUTED)
    body = TextLabel.get_surface(theme.font_body, value, color)
    if max(head.get_width(),body.get_width()) > rect.width-4:
        return
    surface.blit(head,head.get_rect(center=(rect.centerx,rect.centery-10)))
    surface.blit(body,body.get_rect(center=(rect.centerx,rect.centery+9)))
    pygame.draw.line(surface, EDGE, (rect.right-1,rect.top+8), (rect.right-1,rect.bottom-8))


def command(surface, theme, button, price, active, hover, gold):
    rect = button.rect
    border = BRASS if active else (144,182,201) if hover else EDGE
    bg = (83,64,39) if active else (47,71,91) if hover else (34,50,68)
    pygame.draw.rect(surface, bg, rect, border_radius=6)
    pygame.draw.rect(surface, border, rect, 2 if active else 1, border_radius=6)
    center = rect.centery
    show_cost = price is not None and rect.height >= 42
    wide = rect.width >= 104
    font = theme.font_body if wide else theme.font_small
    tx = rect.x + (35 if wide else 7)
    if wide:
        surface.blit(button.icon,(rect.x+9,center-10))
    name = TextLabel.get_surface(font, button.text, BRASS if active else CREAM)
    surface.blit(name,(tx,center-name.get_height()//2-(8 if show_cost else 0)))
    if show_cost:
        affordable = gold is None or price <= gold
        cost = TextLabel.get_surface(theme.font_small, f"${price}", BRASS if affordable else CORAL)
        surface.blit(cost,(tx,center+2))
    shortcut = TextLabel.get_surface(theme.font_small, button.hotkey, MUTED)
    chip = shortcut.get_rect(topright=(rect.right-8,rect.top+7))
    if chip.left >= tx+name.get_width()+3 or (show_cost and chip.top >= center):
        pygame.draw.rect(surface,INK,chip.inflate(7,4),border_radius=3)
        surface.blit(shortcut,chip)

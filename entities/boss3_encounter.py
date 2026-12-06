import pygame

from utilities.settings import WIDTH, HEIGHT, WHITE
from utilities.placeholder import optional_image
from utilities.utils import soften_background
from entities.minibosses.twins import Twins
from entities.minibosses.reflection import Reflection
from entities.minibosses.cutter import Cutter
from entities.puppeteer import Puppeteer

# (name, subtitle, class). The encounter plays them in this order, one at a time.
STAGES = [
    ("The Twins", "Two puppets, one heart", Twins),
    ("The Reflection", "It remembers where you were", Reflection),
    ("The Cutter", "Mind the strings", Cutter),
    ("The Puppeteer", "The strings were always his", Puppeteer),
]

ENCOUNTER_INTRO_TIME = 2.2      # banner before the first stage
STAGE_TRANSITION_TIME = 1.8     # short pause between two stages (the player can still move and shoot)

# Background: if the image exists it is used (dimmed, with the stage color as a veil); otherwise the
# stage color fills the screen. Drop the file at this path to replace the placeholder.
BACKGROUND_DIM = 0.35
BACKGROUND_TINT = (15, 10, 30)
BACKGROUND_BLUR = 2
BACKGROUND_VEIL_ALPHA = 110       # mini-bosses only (the Puppeteer has no veil)

# Pixel-art heart that marks the Puppeteer's hitbox. One "X" = one big pixel.
HEART_SHAPE = [
    ".XXX..XXX.",
    "XXXXXXXXXX",
    "XXXXXXXXXX",
    "XXXXXXXXXX",
    ".XXXXXXXX.",
    "..XXXXXX..",
    "...XXXX...",
    "....XX....",
]
HEART_SIZE = 0.65                          # heart width = hitbox diameter x this (1.0 = as wide as the hitbox)
HEART_CRACK = [4, 5, 4, 5, 4, 4, 4, 4]       # zigzag column of the crack, row by row
HEART_SHINE = [(1, 1), (1, 2), (2, 1)]
# phase -> (fill, outline, shine). Phases 1 and 2 are purple, phase 3 is red.
HEART_COLORS = {1: ((170, 90, 220), (60, 20, 90), (230, 190, 255)),
                2: ((170, 90, 220), (60, 20, 90), (230, 190, 255)),
                3: ((225, 50, 60), (85, 8, 20), (255, 160, 160))}


class Boss3Encounter:
    """Four fights in a row (Twins -> Reflection -> Cutter -> Puppeteer) behind the SAME interface as
    Boss / Boss2, so main.py treats it like any other boss.

    Only one stage is alive at a time (`self.stage`). The encounter only does the bookkeeping:
    progression, transitions, and forwarding of update / draw / hitboxes / take_hit.

    hp / max_hp are those of the CURRENT stage, and hp only reaches 0 when the Puppeteer dies:
    that is what keeps main.py's "boss.hp <= 0 -> win" rule correct.

    state: "transition" (banner, nothing to hit) -> "fight" -> "transition" -> ... -> "victory"
    """

    def __init__(self):
        self.stage_index = 0
        self.stage = STAGES[0][2]()
        self.state = "transition"
        self.timer = ENCOUNTER_INTRO_TIME
        self.timer_total = ENCOUNTER_INTRO_TIME
        self.bullets = None                 # the boss_bullets list (given by update, used for cleanup)
        self.title_font = pygame.font.SysFont("arial", 56)
        self.sub_font = pygame.font.SysFont("arial", 26)
        self.label_font = pygame.font.SysFont("arial", 22)

        self.background = self.load_background()
        if self.background is not None:
            self.background = soften_background(self.background, BACKGROUND_DIM, BACKGROUND_TINT, BACKGROUND_BLUR)
        self.veil = pygame.Surface((WIDTH, HEIGHT))
        self.veil.set_alpha(BACKGROUND_VEIL_ALPHA)
        self.heart_cache = {}

    def load_background(self):
        """Background of the ACTIVE stage (dimmed + blurred), or None while its file does not exist."""
        image = optional_image(self.stage.background_image, size=(WIDTH, HEIGHT), alpha=False)
        self.background_path = self.stage.background_image   # to notice a change of phase (see update)
        if image is None:
            return None
        return soften_background(image, BACKGROUND_DIM, BACKGROUND_TINT, BACKGROUND_BLUR)

    # ---- the interface main.py and the CollisionManager use ----
    @property
    def hitboxes(self):
        """Hitboxes of the active stage (both puppets / both hands included); nothing between stages."""
        return self.stage.hitboxes if self.state == "fight" else []

    @property
    def hp(self):
        return self.stage.hp

    @hp.setter
    def hp(self, value):
        if self.state == "fight":           # debug keys 1/2/3 write boss.hp
            self.stage.hp = value

    @property
    def max_hp(self):
        return self.stage.max_hp

    @property
    def health_ticks(self):
        return self.stage.health_ticks

    @property
    def x(self):
        return getattr(self.stage, "x", WIDTH // 2)

    @property
    def y(self):
        return getattr(self.stage, "y", HEIGHT // 2)

    def invulnerable(self):
        return self.state != "fight" or self.stage.invulnerable()

    def deals_contact_damage(self):
        return self.state == "fight" and self.stage.deals_contact_damage()

    def phase_color(self):
        return self.stage.phase_color()

    def take_hit(self, damage=1):
        if self.state != "fight":
            return                          # several bullets can land in the frame a stage dies
        self.stage.take_hit(damage)
        if self.stage.hp <= 0:
            self.stage_defeated()

    # ---- progression ----
    def stage_defeated(self):
        # Boss hazards only ever belong to the active boss (same rule as Boss 1 / Boss 2 phase changes),
        # so clearing the list removes this stage's bullets, strings, mines and walls, and nothing else.
        if self.bullets is not None:
            self.bullets.clear()
        if self.stage_index == len(STAGES) - 1:
            self.state = "victory"          # the Puppeteer stays as the current stage, with hp <= 0
            return
        self.stage_index += 1
        self.stage = STAGES[self.stage_index][2]()
        self.background = self.load_background()
        self.state = "transition"
        self.timer = self.timer_total = STAGE_TRANSITION_TIME

    def debug_skip(self):
        """Debug (K key): kill the current stage."""
        if self.state == "fight":
            self.stage.hp = 0
            self.stage_defeated()

    # ---- update ----
    def update(self, dt, bullets, player):
        self.bullets = bullets
        if self.state == "transition":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "fight"
        elif self.state == "fight":
            self.stage.update(dt, bullets, player)
            if self.stage.background_image != self.background_path:   # e.g. the Puppeteer enters phase 3
                self.background = self.load_background()

    # ---- draw ----
    def draw_background(self, surf):
        # The mini-bosses keep their colored veil (their own background_color()); the Puppeteer has none.
        veil_color = None if isinstance(self.stage, Puppeteer) else self.stage.background_color()
        if self.background is not None:
            surf.blit(self.background, (0, 0))
            if veil_color is not None:
                self.veil.fill(veil_color)
                surf.blit(self.veil, (0, 0))
        else:
            surf.fill(veil_color if veil_color is not None else BACKGROUND_TINT)

    # ---- heart marker: shows where the Puppeteer's hitbox is ----
    def heart_phase(self):
        return self.stage.phase

    def build_heart(self, phase, scale):
        grid = HEART_SHAPE
        rows, cols = len(grid), len(grid[0])
        cells = {(r, c) for r in range(rows) for c in range(cols) if grid[r][c] == "X"}
        crack = {(r, HEART_CRACK[r]) for r in range(rows)}
        if phase == 2:                       # a hairline crack in the upper half
            cells -= {cell for cell in crack if 1 <= cell[0] <= 4}
        elif phase >= 3:                     # split in two, the right half has slipped
            left = {(r, c) for (r, c) in cells if c < HEART_CRACK[r]}
            right = {(r + 1, c + 1) for (r, c) in cells if c > HEART_CRACK[r]}
            cells = left | right
            cells -= {(0, 1), (3, 0), (6, 3)}   # a few chips missing
        fill, outline, shine = HEART_COLORS[min(phase, 3)]
        pad = 2
        surf = pygame.Surface(((cols + pad * 2) * scale, (rows + pad * 2) * scale), pygame.SRCALPHA)
        for (r, c) in cells:
            empty_near = any((r + dr, c + dc) not in cells for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            color = outline if empty_near else fill
            pygame.draw.rect(surf, color, ((c + pad) * scale, (r + pad) * scale, scale, scale))
        for (r, c) in HEART_SHINE:
            if (r, c) in cells and phase < 3:
                pygame.draw.rect(surf, shine, ((c + pad) * scale, (r + pad) * scale, scale, scale))
        return surf

    def draw_boss_marker(self, surf):
        """Pixel-art heart on the Puppeteer's hitbox: intact purple, cracked purple, then broken red."""
        stage = self.stage
        scale = max(1, round(2 * stage.hitboxes[0].radius * HEART_SIZE / len(HEART_SHAPE[0])))
        key = (self.heart_phase(), scale)
        if key not in self.heart_cache:
            self.heart_cache[key] = self.build_heart(*key)
        img = self.heart_cache[key]
        surf.blit(img, img.get_rect(center=(int(stage.x), int(stage.y))))

    def draw(self, surf):
        if self.state == "fight":
            self.stage.draw(surf)
            if isinstance(self.stage, Puppeteer):
                self.draw_boss_marker(surf)
        elif self.state == "transition":
            self.draw_banner(surf)
        name = STAGES[self.stage_index][0]
        label = self.label_font.render(f"{self.stage_index + 1}/{len(STAGES)}  {name}", True, WHITE)
        surf.blit(label, (10, 44))

    def draw_banner(self, surf):
        """Stage name in the middle of the screen, fading in and out."""
        name, subtitle, _ = STAGES[self.stage_index]
        elapsed = self.timer_total - self.timer
        alpha = int(255 * max(0.0, min(1.0, elapsed / 0.3, self.timer / 0.4)))
        for text, font, y in ((name, self.title_font, HEIGHT // 2 - 20), (subtitle, self.sub_font, HEIGHT // 2 + 30)):
            img = font.render(text, True, WHITE)
            img.set_alpha(alpha)
            surf.blit(img, img.get_rect(center=(WIDTH // 2, y)))

    def draw_front(self, surf):
        if self.state == "fight" and hasattr(self.stage, "draw_front"):
            self.stage.draw_front(surf)
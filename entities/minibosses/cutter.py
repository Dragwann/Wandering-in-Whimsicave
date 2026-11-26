import pygame

from utilities.settings import WIDTH, ORANGE, WHITE, WARNING
from utilities.hitbox import Hitbox
from utilities.placeholder import PlaceholderSprite
from projectiles.hazards import String, STRING_TELEGRAPH_TIME

# Visuals (drop a PNG at HAND_*_IMAGE to replace the placeholder; the hitbox does not change)
HAND_LEFT_IMAGE = "entities/Boss3_Miniboss3_1.png"
HAND_RIGHT_IMAGE = "entities/Boss3_Miniboss3_2.png"
HAND_DRAW_HEIGHT = 270
HAND_PLACEHOLDER_SIZE = (80, 110)
HAND_COLOR = (230, 200, 170)
BACKGROUND_IMAGE = "backgrounds/Boss3_Miniboss3_background.jpg"   # cutter.py

# Cutter values
CUTTER_MAX_HP = 150                    # ONE pool for both hands
HAND_HITBOX_SIZE = (70, 100)           # rectangle hitbox of EACH hand (width, height)
HAND_REST_Y = 75
HAND_REST_X = (260, 700)               # left hand, right hand
HAND_STRING_OFFSET = 55                # the vertical strings start this far below the hand center
HAND_ENTER_TIME = 0.6                  # hands come down from above, invulnerable (short: no dead time)
HAND_ENTER_OFFSET = 180
CUTTER_FIRST_ATTACK_DELAY = 0.3
HAND_MOVE_TIME = 0.5                   # hands slide to their attack position WHILE the lanes are warning
HAND_RECOVER_TIME = 0.5                # hands slide back to their rest position
CUTTER_ATTACK_GAP = 0.3                # pause before the next (non chained) volley starts
CUTTER_ENRAGED_TELEGRAPH = 0.65        # below 50% HP the default warning (STRING_TELEGRAPH_TIME) becomes this long;
                                       # volleys with their own "telegraph" are shortened by the same ratio

# Horizontal rope (grid pattern). The vertical ropes are the String of hazards.py.
HROPE_THICKNESS = 22                   # hitbox height = drawn height
HROPE_EXTEND_SPEED = 6400              # px/s: crosses the screen as fast as a vertical string drops
HROPE_HOLD_TIME = 0.45
HROPE_RETRACT_SPEED = 7200

# Rounds, played in order, then the Cutter loops back to round 1.
# A volley = {"hands": {hand: x it slides to},          (optional: hands that stay put are left out)
#             "ropes": [x of every vertical rope],
#             "rows": [y of every horizontal rope],      (optional, the grid)
#             "side": "left" / "right",                  (which wall the horizontal ropes come from)
#             "from_top": True,                          (vertical ropes hang from the top of the screen, not from the hands)
#             "telegraph": seconds,                      (optional)
#             "chain": True}                             (optional: the NEXT volley starts as soon as this one
#                                                         is fully extended, so the player never gets a pause)
# ALL ropes of a volley are shot together. The lanes start blinking immediately, while the hands slide.
# hand: 0 = left, 1 = right. Keep >= ~120 px between two neighbouring ropes so there is always a lane.
ROUND_1 = [   # 3 ropes each
    {"hands": {0: 300}, "ropes": [150, 300, 450], "telegraph": 1.0},
    {"hands": {1: 660}, "ropes": [510, 660, 810], "telegraph": 1.0},
]
ROUND_2 = [   # 6 ropes all over the screen, both hands
    {"hands": {0: 250, 1: 730}, "ropes": [90, 250, 410, 570, 730, 890], "telegraph": 1.1},
]
ROUND_3 = [   # the grid: three grids in a row. The two layouts interleave (a rope every 70 px once you add
              # them up), so no spot stays safe for the whole chain: you have to keep moving.
              # "from_top": the ropes hang from the top of the screen, so the strip above the hands is not a hideout.
    {"hands": {0: 250, 1: 730}, "ropes": [60, 200, 340, 480, 620, 760, 900], "rows": [270, 410], "side": "left",
     "telegraph": 1.1, "from_top": True, "chain": True},
    {"ropes": [130, 270, 410, 550, 690, 830], "rows": [230, 370], "side": "right",
     "telegraph": 0.8, "from_top": True, "chain": True},
    {"ropes": [60, 200, 340, 480, 620, 760, 900], "rows": [270, 410], "side": "left",
     "telegraph": 0.8, "from_top": True},
]
CUTTER_ROUNDS = [ROUND_1, ROUND_2, ROUND_3]
CUTTER_SEQUENCE = [volley for round_ in CUTTER_ROUNDS for volley in round_]


class SideString:
    """Horizontal rope shot from a side wall (the grid). Same life cycle as String in hazards.py:
    telegraph (outline, harmless) -> extend -> hold -> retract -> dead.

    x, y = anchor on the wall (the rope is centered vertically on y). Its hitbox width and offset
    follow `length` every frame, so what is drawn is exactly what hurts.
    """

    def __init__(self, y, side, telegraph_time):
        self.x = 0 if side == "left" else WIDTH
        self.y = y
        self.sign = 1 if side == "left" else -1
        self.length = 0.0
        self.state = "telegraph"
        self.timer = telegraph_time
        self.dead = False
        self.hitboxes = [Hitbox.rect(self, 0.0, HROPE_THICKNESS, enabled=False)]

    def update(self, dt, spawn=None):
        if self.state == "telegraph":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "extend"
        elif self.state == "extend":
            self.length = min(WIDTH, self.length + HROPE_EXTEND_SPEED * dt)
            if self.length >= WIDTH:
                self.state = "hold"
                self.timer = HROPE_HOLD_TIME
        elif self.state == "hold":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "retract"
        elif self.state == "retract":
            self.length = max(0.0, self.length - HROPE_RETRACT_SPEED * dt)
            if self.length <= 0:
                self.dead = True
        box = self.hitboxes[0]
        box.width = self.length
        box.offset_x = self.sign * self.length / 2
        box.enabled = self.state in ("extend", "hold", "retract") and self.length > 0

    def offscreen(self):
        return False   # anchored on a wall: it only expires

    def draw(self, surf):
        top = int(self.y - HROPE_THICKNESS / 2)
        if self.state == "telegraph":
            if int(self.timer * 12) % 2 == 0:
                pygame.draw.rect(surf, WARNING, (0, top, WIDTH, HROPE_THICKNESS), 3)
        elif self.length > 0:
            left = 0 if self.sign == 1 else int(WIDTH - self.length)
            pygame.draw.rect(surf, WHITE, (left, top, int(self.length), HROPE_THICKNESS))
            tip_x = int(self.length) if self.sign == 1 else int(WIDTH - self.length)
            pygame.draw.circle(surf, WARNING, (tip_x, int(self.y)), HROPE_THICKNESS // 2)


class Hand:
    """One hand: a position, a rectangle hitbox and a sprite. Health lives in Cutter (shared pool)."""

    def __init__(self, rest_x, image, label):
        self.rest_x = rest_x
        self.x, self.y = rest_x, HAND_REST_Y - HAND_ENTER_OFFSET
        self.hitboxes = [Hitbox.rect(self, *HAND_HITBOX_SIZE)]
        self.sprite = PlaceholderSprite(image, HAND_DRAW_HEIGHT, HAND_PLACEHOLDER_SIZE, HAND_COLOR, "rect", label)


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


class Cutter:
    """The Puppeteer's two hands. Each volley of CUTTER_SEQUENCE: the lanes start blinking at once, the
    hand(s) involved slide to a predefined x meanwhile, then all the ropes shoot together and retract.
    A "chain" volley launches the next one as soon as it is fully out (the grid never lets go).
    When the last volley of a chain is gone the hands go back to rest and the next volley starts.

    States: enter -> idle -> attack (ropes alive) -> recover -> idle -> ...
    """

    max_hp = CUTTER_MAX_HP
    health_ticks = ()
    background_image = BACKGROUND_IMAGE

    def __init__(self):
        self.hp = self.max_hp
        self.hands = [Hand(HAND_REST_X[0], HAND_LEFT_IMAGE, "HAND L"),
                      Hand(HAND_REST_X[1], HAND_RIGHT_IMAGE, "HAND R")]
        self.state = "enter"
        self.timer = HAND_ENTER_TIME
        self.attack_index = 0
        self.volley = None                 # the volley being played
        self.volley_ropes = []             # the ropes of that volley
        self.strings = []                  # every rope alive in this chain (volleys can overlap in a chain)
        self.moved = set()                 # hands that left their rest position
        self.slide_timer = 0.0
        self.slide_from = {}               # hand index -> x at the start of a slide
        self.slide_to = {}                 # hand index -> x at the end of a slide

    # ---- interface shared by every boss / stage ----
    @property
    def hitboxes(self):
        return [box for hand in self.hands for box in hand.hitboxes]

    def invulnerable(self):
        return self.state == "enter"

    def deals_contact_damage(self):
        return not self.invulnerable()

    def take_hit(self, damage=1):
        if not self.invulnerable():
            self.hp -= damage

    def phase_color(self):
        return ORANGE

    def background_color(self):
        return (40, 22, 38)

    def round_number(self):
        """1, 2 or 3: which round the volley in progress belongs to (debug / HUD)."""
        index = (self.attack_index - 1) % len(CUTTER_SEQUENCE)
        for n, round_ in enumerate(CUTTER_ROUNDS, start=1):
            if index < len(round_):
                return n
            index -= len(round_)
        return 1

    # ---- volleys ----
    def start_volley(self, bullets):
        self.volley = CUTTER_SEQUENCE[self.attack_index % len(CUTTER_SEQUENCE)]
        self.attack_index += 1
        v = self.volley

        telegraph = v.get("telegraph", STRING_TELEGRAPH_TIME)
        if self.hp <= self.max_hp / 2:
            telegraph *= CUTTER_ENRAGED_TELEGRAPH / STRING_TELEGRAPH_TIME
        anchor_y = 0 if v.get("from_top") else HAND_REST_Y + HAND_STRING_OFFSET   # hands are at rest height once entered
        ropes = [String(x, anchor_y, telegraph) for x in v["ropes"]]
        ropes += [SideString(y, v.get("side", "left"), telegraph) for y in v.get("rows", [])]
        bullets.extend(ropes)
        self.volley_ropes = ropes
        self.strings.extend(ropes)

        if v.get("hands"):
            self.slide_to = dict(v["hands"])
            self.slide_from = {i: self.hands[i].x for i in self.slide_to}
            self.moved.update(self.slide_to)
            self.slide_timer = HAND_MOVE_TIME
        self.state = "attack"

    def slide(self, remaining, total):
        """Place every sliding hand along its slide (slide_from -> slide_to); `remaining` counts down to 0."""
        t = smooth(1 - remaining / total)
        for i, target in self.slide_to.items():
            start = self.slide_from[i]
            self.hands[i].x = start + (target - start) * t

    # ---- update ----
    def update(self, dt, bullets, player):
        if self.state == "enter":
            self.timer -= dt
            drop = smooth(self.timer / HAND_ENTER_TIME) * HAND_ENTER_OFFSET
            for h in self.hands:
                h.y = HAND_REST_Y - drop
            if self.timer <= 0:
                self.state, self.timer = "idle", CUTTER_FIRST_ATTACK_DELAY

        elif self.state == "idle":
            self.timer -= dt
            if self.timer <= 0:
                self.start_volley(bullets)

        elif self.state == "attack":
            if self.slide_timer > 0:
                self.slide_timer = max(0.0, self.slide_timer - dt)
                self.slide(self.slide_timer, HAND_MOVE_TIME)
            # each rope handles its own warning / extension / retraction; we only watch them
            fully_out = all(r.state in ("hold", "retract") or r.dead for r in self.volley_ropes)
            if self.volley.get("chain") and fully_out:
                self.start_volley(bullets)                  # grid: no pause, the next lanes are already blinking
            elif all(r.dead for r in self.strings):
                self.strings = []
                self.slide_from = {i: self.hands[i].x for i in self.moved}
                self.slide_to = {i: self.hands[i].rest_x for i in self.moved}
                self.moved = set()
                self.state, self.timer = "recover", HAND_RECOVER_TIME

        elif self.state == "recover":
            self.timer -= dt
            self.slide(self.timer, HAND_RECOVER_TIME)
            if self.timer <= 0:
                for i, target in self.slide_to.items():
                    self.hands[i].x = target
                self.slide_to = {}
                self.state, self.timer = "idle", CUTTER_ATTACK_GAP

    # ---- draw ----
    def draw_background(self, surf):
        pass

    def draw(self, surf):
        for hand in self.hands:
            hand.sprite.draw(surf, hand.x, hand.y)

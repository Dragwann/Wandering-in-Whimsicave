import math
import os
import random

from utilities.settings import WIDTH, HEIGHT, WHITE, PURPLE, PINK, CRIMSON, YELLOW, ORANGE, ASSET_DIR
from utilities.hitbox import Hitbox
from utilities.placeholder import PlaceholderSprite
from utilities.attack_patterns import fire_pattern, pat

# Visuals (drop a PNG at PUPPETEER_IMAGE to replace the placeholder; the hitbox does not change)
# One look per phase (phase number -> asset). Change a height here if one of the sprites looks too big/small.
PUPPETEER_IMAGES = {1: "entities/Boss3_asset.png",
                    2: "entities/Boss3_asset_2.png",
                    3: "entities/Boss3_asset_3_1.png"}
PUPPETEER_DRAW_HEIGHTS = {1: 800, 2: 800, 3: 800}
PUPPETEER_PLACEHOLDER_SIZE = (180, 300)
# Background: phases 1 and 2 share the same one, phase 3 is the red one.
BACKGROUND_IMAGES = {1: "backgrounds/Boss3_background.jpg",
                     2: "backgrounds/Boss3_background.jpg",
                     3: "backgrounds/Boss3_background_22.jpg"}
DEMON_PHASE = 3                          # from this phase on, every projectile uses its "_demon" asset
# Demon version of an asset = same name + "_demon" (spider.png -> spider_demon.png). Exceptions go here.
DEMON_OVERRIDES = {"projectiles/yarn_ball_puppeteer.png": "projectiles/yarn_ball_demon.png"}


def demon_image(path):
    """Demon version of a projectile asset; the original path if no demon file exists."""
    if not path:
        return path
    if path in DEMON_OVERRIDES:
        return DEMON_OVERRIDES[path]
    root, ext = os.path.splitext(path)
    candidate = f"{root}_demon{ext}"
    return candidate if (ASSET_DIR / candidate).exists() else path
PUPPETEER_BULLET_IMAGE = "projectiles/puppeteer_shot.png"
PUPPETEER_RAIN_IMAGE = "projectiles/spider.png"
PUPPETEER_MINE_IMAGE = "projectiles/blackhole.png"
PUPPETEER_EYE_IMAGE = "projectiles/eye.png"
PUPPETEER_WALL_IMAGE = "projectiles/centipede.png"
PUPPETEER_WAVE_IMAGE = "projectiles/bat.png"
PUPPETEER_CURTAIN_IMAGE = "projectiles/flying_fire.png"
PUPPETEER_BURST_IMAGE = "projectiles/yarn_ball_puppeteer.png"

# Puppeteer values
PUPPETEER_MAX_HP = 500                  # ONE pool for the 3 phases, never reset
PUPPETEER_HITBOX_RADIUS = 80            # circle hitbox, independent from the sprite size
PUPPETEER_BASE_X = WIDTH - 130
PUPPETEER_TRANSITION_TIME = 1.2         # invulnerable and silent between phases
PUPPETEER_FIRST_ATTACK_DELAY = 1.0      # pause before the first step of a phase
INTERRUPT_FLASH_TIME = 0.3              # the boss blinks white when it cuts its own sequence

# ---- attack building blocks (see attack_patterns.py for every key) ----
AIMED = {"type": "fan", "count": 1, "speed": 340, "radius": 13, "image": PUPPETEER_BULLET_IMAGE}
FAN = pat(AIMED, count=3, spread=30, speed=310, radius=12)
# bullets appear in a ring around the boss, stay still for 0.6 s (hold), then fly outward
BURST = {"type": "ring", "count": 12, "speed": 230, "spawn_radius": 110, "hold": 0.6, "radius": 11, "image": PUPPETEER_BURST_IMAGE, "image_height": 30}
# bullets appear around the PLAYER, wait, then all fly toward the spot where the player was.
# FAIR VERSION: fewer bullets (7 -> ~51 deg between two bullets instead of 36), smaller, slower,
# longer hold. The player has time to read the ring and walk out between two bullets.
CLOSING = {"type": "ring", "count": 7, "speed": 210, "center": "player", "spawn_radius": 200,
           "inward": True, "hold": 1.1, "radius": 10, "image": PUPPETEER_EYE_IMAGE, "image_height": 30}
# a vertical line of bullets with a hole in it; ghosts (arm) and still (hold) for 0.7 s so the hole can be read
CURTAIN = {"type": "curtain", "spacing": 46, "gap": 0.5, "gap_size": 150, "speed": 220,
           "hold": 0.7, "arm": 0.7, "radius": 14, "image": PUPPETEER_CURTAIN_IMAGE, "image_height": 40}
RAIN = {"type": "rain", "image": PUPPETEER_RAIN_IMAGE}
WAVE = {"type": "wave", "count": 1, "image": PUPPETEER_WAVE_IMAGE, "image_height": 30}
MINE = {"type": "mine", "at": "player", "image": PUPPETEER_MINE_IMAGE, "radius": 20, "image_height": 90}
WALL = {"type": "wall", "lane": 1, "image": PUPPETEER_WALL_IMAGE, "radius": 20, "speed": 200}

# ---- phases ----
# "sequence": list of steps (patterns, wait). All the patterns of a step are queued together; a pattern
#   with "delay" fires that many seconds after the step starts. `wait` = seconds before the next step.
#   A phase loops over its sequence.
# "random_order": True = the next step is picked at random (never the same step twice in a row).
# "heavy_steps" / "heavy_gap": steps containing walls. After one, at least `heavy_gap` other steps
#   must be played before the next heavy one (walls last ~4 s: this guarantees a safe lane).
# "interrupts": predefined opportunities to CUT the sequence:
#   step / after  = when: `after` seconds after step `step` started
#   cooldown      = minimum time between two uses (the first use is also `cooldown` seconds into the phase)
#   attack        = (patterns, wait), played instead of what the sequence had left to do
#   resume        = "restart" (back to step 0) or "next" (continue after the interrupted step)
#   Cutting only cancels what was still PENDING. Bullets already in the air are never touched.
# tempo divides every wait and delay; move_* describe the movement (see move()).
PHASES = {
    1: {   # The Test: familiar attacks, in an unexpected order
        "color": PURPLE, "tempo": 1.0,
        "move_speed": 0.7, "move_range": 50, "sway": 20, "harmonic": 0.0,
        "sequence": [
            ([AIMED], 1.0),
            ([AIMED, pat(AIMED, delay=0.35)], 1.4),                       # double tap
            ([RAIN], 1.8),
            ([BURST], 1.6),
            ([FAN, pat(FAN, delay=0.6)], 1.8),
        ],
        "interrupts": [
            {"step": 1, "after": 0.2, "cooldown": 9.0, "resume": "restart",
             "attack": ([pat(FAN, count=7, spread=84, speed=300, delay=0.3)], 1.6)},
            {"step": 4, "after": 0.3, "cooldown": 12.0, "resume": "next",
             "attack": ([pat(CLOSING, delay=0.2)], 2.2)},
        ],
    },
    2: {   # Pressure: denser, faster, more delayed bullets
        "color": PINK, "tempo": 1.15,
        "move_speed": 0.8, "move_range": 50, "sway": 45, "harmonic": 0.15,
        "sequence": [
            ([FAN, pat(AIMED, delay=0.3), pat(AIMED, delay=0.6)], 1.0),
            ([pat(CURTAIN, gap=0.25)], 1.5),
            ([RAIN, pat(FAN, delay=0.7)], 1.5),
            ([pat(BURST, count=14), pat(MINE, delay=0.2)], 1.4),
            ([CLOSING, pat(AIMED, delay=1.0)], 1.6),
            ([pat(CURTAIN, gap=0.75), pat(WAVE, delay=0.5)], 1.6),
        ],
        "interrupts": [
            {"step": 0, "after": 0.35, "cooldown": 7.0, "resume": "restart",
             "attack": ([pat(FAN, count=9, spread=100, speed=300, delay=0.3), pat(MINE, delay=0.7)], 1.4)},
            {"step": 3, "after": 0.4, "cooldown": 10.0, "resume": "next",
             "attack": ([pat(CURTAIN, gap=0.5, gap_size=140, delay=0.25), pat(AIMED, delay=0.9)], 1.6)},
        ],
    },
    3: {   # Chaos: the nastiest patterns, RANDOM order, but always readable and escapable
        "color": CRIMSON, "tempo": 1.15,
        "move_speed": 0.95, "move_range": 50, "sway": 90, "harmonic": 0.35,
        "random_order": True,
        "heavy_steps": (2, 5),          # the two steps with walls
        "heavy_gap": 2,                 # >= 2 non-wall steps between two wall steps
        "sequence": [
            # 0: curtain (wide hole) + one aimed shot
            ([pat(CURTAIN, gap=0.7, gap_size=190, speed=200), pat(AIMED, delay=1.1)], 1.5),
            # 1: curtain, hole on the other side
            ([pat(CURTAIN, gap=0.25, gap_size=190, speed=200)], 1.7),
            # 2 (heavy): middle wall + fan
            ([WALL, pat(FAN, count=5, spread=50, speed=290, delay=0.8)], 1.6),
            # 3: burst, THEN closing (1 s later, so the two never have to be dodged at once)
            ([pat(BURST, count=12, spawn_radius=140), pat(CLOSING, delay=1.0)], 2.4),
            # 4: waves + rain
            ([pat(WAVE, count=3, spread=40), pat(RAIN, delay=0.7)], 1.5),
            # 5 (heavy): top + bottom walls (middle lane stays safe) + aimed shot
            ([pat(WALL, lane=0), pat(WALL, lane=2), pat(AIMED, delay=1.2)], 2.4),
        ],
        "interrupts": [
            # no walls in any interrupt: an interrupt can never close the last safe lane
            {"step": 0, "after": 0.5, "cooldown": 9.0, "resume": "restart",
             "attack": ([pat(FAN, count=7, spread=70, speed=310, delay=0.3),
                         pat(MINE, delay=0.8),
                         pat(FAN, count=7, spread=70, speed=310, delay=1.3)], 1.8)},
            {"step": 3, "after": 0.3, "cooldown": 11.0, "resume": "next",
             "attack": ([pat(FAN, count=5, spread=60, speed=300, delay=0.3),
                         pat(CLOSING, delay=1.0)], 2.2)},
            {"step": 4, "after": 0.4, "cooldown": 13.0, "resume": "restart",
             "attack": ([pat(BURST, count=14, spawn_radius=160, hold=0.8, delay=0.3)], 1.8)},
        ],
    },
}


def _validate_phases():
    """Catches typos in the data at import time: an interrupt must point at a real step, and must be
    able to happen before that step ends."""
    for number, cfg in PHASES.items():
        sequence = cfg["sequence"]
        for it in cfg["interrupts"]:
            assert 0 <= it["step"] < len(sequence), f"phase {number}: unknown step {it['step']}"
            assert it["after"] < sequence[it["step"]][1] / cfg["tempo"], \
                f"phase {number}: interrupt after {it['after']} s can never happen in step {it['step']}"
            assert it["resume"] in ("restart", "next")
        for i in cfg.get("heavy_steps", ()):
            assert 0 <= i < len(sequence), f"phase {number}: unknown heavy step {i}"


_validate_phases()


class Puppeteer:
    """Final boss. One entity, three phases (HP thresholds like Boss 1 / Boss 2, HP never reset).

    Attacks: the phase's sequence runs step after step. Each step queues its patterns in
    `self.pending` (pattern, time left). An interruption empties `pending` and queues its own attack:
    only the actions not fired yet are lost.
    """

    max_hp = PUPPETEER_MAX_HP
    health_ticks = (1 / 3, 2 / 3)

    @property
    def background_image(self):
        """Changes with the phase: Boss3Encounter notices it and reloads the background."""
        return BACKGROUND_IMAGES[self.phase]

    def __init__(self, hitbox_radius=PUPPETEER_HITBOX_RADIUS):
        self.x, self.y = PUPPETEER_BASE_X, HEIGHT // 3
        self.hp = self.max_hp
        self.phase = 1
        self.move_angle = 0.0
        self.transition_timer = 0.0
        self.flash_timer = 0.0
        self.interrupt_count = 0            # how many times a sequence was cut (debug / tests)
        # Hitbox = the ONLY place where the boss's collision size lives (add weak points to this list).
        self.hitboxes = [Hitbox.circle(self, hitbox_radius)]
        self.sprites = {n: PlaceholderSprite(PUPPETEER_IMAGES[n], PUPPETEER_DRAW_HEIGHTS[n],
                                             PUPPETEER_PLACEHOLDER_SIZE, PHASES[n]["color"],
                                             "ellipse", f"PUPPETEER {n}")
                        for n in PUPPETEER_IMAGES}
        self.reset_sequence()

    # ---- HP / phases ----
    def get_phase(self):
        ratio = self.hp / self.max_hp
        if ratio > 2 / 3:
            return 1
        if ratio > 1 / 3:
            return 2
        return 3

    def phase_color(self):
        return WHITE if self.flashing() else PHASES[self.phase]["color"]

    def background_color(self):
        # veil over the background: same for phases 1 and 2 (same background), red for phase 3
        return {1: (40, 16, 34), 2: (40, 16, 34), 3: (92, 8, 14)}[self.phase]

    def flashing(self):
        blinking = self.invulnerable() or self.flash_timer > 0
        timer = self.transition_timer if self.invulnerable() else self.flash_timer
        return blinking and int(timer * 10) % 2 == 0

    def invulnerable(self):
        return self.transition_timer > 0

    def deals_contact_damage(self):
        return not self.invulnerable()

    def take_hit(self, damage=1):
        if not self.invulnerable():
            self.hp -= damage

    def start_phase(self, new_phase, bullets):
        self.phase = new_phase
        self.transition_timer = PUPPETEER_TRANSITION_TIME
        bullets.clear()   # clean slate so the player can breathe (same convention as Boss 1 / Boss 2)
        self.reset_sequence()

    def skinned(self, spec):
        """The spec to fire: in the demon phase every projectile image is swapped for its demon version."""
        if self.phase < DEMON_PHASE or not spec.get("image"):
            return spec
        return {**spec, "image": demon_image(spec["image"])}

    # ---- sequence runner ----
    def reset_sequence(self):
        cfg = PHASES[self.phase]
        self.step_index = 0                 # next step to start (ordered phases)
        self.last_step = None               # last step played (random phases: no immediate repeat)
        self.since_heavy = 99               # steps played since the last wall step
        self.step_timer = PUPPETEER_FIRST_ATTACK_DELAY
        self.step_elapsed = 0.0             # time since the current step started
        self.current_step = None            # step in progress (None = right after an interruption)
        self.pending = []                   # [time_left, pattern] still to fire
        self.interrupt_cooldowns = [it["cooldown"] for it in cfg["interrupts"]]

    def pick_step(self, cfg):
        """Index of the step to play now: next in line, or random (phase 3) with fairness rules."""
        if not cfg.get("random_order"):
            return self.step_index
        heavy = cfg.get("heavy_steps", ())
        options = [i for i in range(len(cfg["sequence"])) if i != self.last_step]
        if self.since_heavy < cfg.get("heavy_gap", 0):
            options = [i for i in options if i not in heavy]   # no wall step too soon
        return random.choice(options)

    def start_step(self, cfg):
        index = self.pick_step(cfg)
        specs, wait = cfg["sequence"][index]
        for spec in specs:
            self.pending.append([spec.get("delay", 0.0) / cfg["tempo"], spec])
        self.current_step = index
        self.last_step = index
        self.since_heavy = 0 if index in cfg.get("heavy_steps", ()) else self.since_heavy + 1
        self.step_elapsed = 0.0
        self.step_timer = wait / cfg["tempo"]
        self.step_index = (index + 1) % len(cfg["sequence"])

    def interrupt(self, n, cfg):
        it = cfg["interrupts"][n]
        self.interrupt_count += 1
        self.interrupt_cooldowns[n] = it["cooldown"]
        self.pending = []                   # cancel what the sequence still had to do (bullets in the air stay)
        specs, wait = it["attack"]
        for spec in specs:
            self.pending.append([spec.get("delay", 0.0) / cfg["tempo"], spec])
        self.step_timer = wait / cfg["tempo"]
        self.step_index = 0 if it["resume"] == "restart" else (it["step"] + 1) % len(cfg["sequence"])
        self.current_step = None            # an interruption can not be interrupted
        self.flash_timer = INTERRUPT_FLASH_TIME

    def run_sequence(self, dt, cfg, bullets, player):
        self.interrupt_cooldowns = [max(0.0, c - dt) for c in self.interrupt_cooldowns]

        # 1) interruption opportunities (only while a step is in progress, and only if the cooldown allows)
        if self.current_step is not None:
            self.step_elapsed += dt
            for n, it in enumerate(cfg["interrupts"]):
                if (it["step"] == self.current_step and self.step_elapsed >= it["after"]
                        and self.interrupt_cooldowns[n] <= 0):
                    self.interrupt(n, cfg)
                    break

        # 2) next step of the sequence
        self.step_timer -= dt
        if self.step_timer <= 0:
            self.start_step(cfg)

        # 3) fire the patterns whose activation delay is over
        still_waiting = []
        for item in self.pending:
            item[0] -= dt
            if item[0] <= 0:
                fire_pattern(self.skinned(item[1]), self.x, self.y, player, bullets)
            else:
                still_waiting.append(item)
        self.pending = still_waiting

    # ---- movement ----
    def move(self, dt, cfg):
        """Vertical slow sine (+ a faster harmonic in the late phases) and a horizontal sway,
        so the shots come from varying angles. Always on the right side."""
        self.move_angle += dt * cfg["move_speed"]
        a, h = self.move_angle, cfg["harmonic"]
        self.y = HEIGHT // 2 + (math.sin(a) * (1 - h) + math.sin(a * 2.3) * h) * cfg["move_range"]
        self.x = PUPPETEER_BASE_X + math.sin(a * 0.5) * cfg["sway"]

    # ---- update ----
    def update(self, dt, bullets, player):
        if self.get_phase() != self.phase:
            self.start_phase(self.get_phase(), bullets)
        cfg = PHASES[self.phase]
        self.move(dt, cfg)
        if self.flash_timer > 0:
            self.flash_timer -= dt

        if self.transition_timer > 0:       # invulnerable and silent
            self.transition_timer -= dt
            return
        self.run_sequence(dt, cfg, bullets, player)

    # ---- draw ----
    def draw_background(self, surf):
        pass

    def draw(self, surf):
        self.sprites[self.phase].draw(surf, self.x, self.y, flash=self.flashing())
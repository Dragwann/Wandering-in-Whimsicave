import sys
import math
import pygame

from utilities.settings import (WIDTH, HEIGHT, FPS, DEBUG_KEYS, WHITE, SHOW_HITBOXES,
                                SHOW_BOSS_HEALTH_BAR, JOY_BTN_RESTART, CROSSHAIR_DISTANCE,
                                BOSS_RUSH_ORDER, MODE_LIVES)
from utilities.collision import CollisionManager
from utilities.controls import read_input
from entities.player import Player
from entities.boss1 import Boss
from entities.boss2 import Boss2
from entities.boss3_encounter import Boss3Encounter
from utilities.ui import draw_crosshair, draw_health_bar, LifeCounter
from scenes.menu import BOSS_NAMES, Menu


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.FULLSCREEN | pygame.SCALED, vsync=1)
    pygame.display.set_caption("Wandering in Whimsicave")
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("arial", 28)
    menu = Menu()
    collisions = CollisionManager()

    BOSS_CLASSES = (Boss, Boss2, Boss3Encounter)
    run_pos = None        # None = single boss, otherwise position in BOSS_RUSH_ORDER
    life_counter = None

    def new_game(selection):
        """0-2 = one boss. Entries of MODE_LIVES = every boss in a row, that many lives for the whole run."""
        nonlocal run_pos, life_counter
        if selection in MODE_LIVES:
            run_pos = 0
            boss = BOSS_CLASSES[BOSS_RUSH_ORDER[0]]()
            player = Player(lives=MODE_LIVES[selection])
        else:
            run_pos = None
            boss = BOSS_CLASSES[selection]()
            player = Player()
        life_counter = LifeCounter(player.max_lives)
        return player, boss, [], [], "playing"

    selected = 0
    player, boss, player_bullets, boss_bullets, state = new_game(selected)
    state = "menu"        # the game opens on the boss select screen       # the game opens on the boss select screen
    god_mode = False
    aim_mode = "mouse"
    aim_dir = (1.0, 0.0)

    # connected controllers, by instance id (so pads can be plugged in/out while playing)
    joysticks = {}
    for i in range(pygame.joystick.get_count()):
        joy = pygame.joystick.Joystick(i)
        joysticks[joy.get_instance_id()] = joy

    # debug: key -> boss HP fraction (just inside each phase)
    debug_phase_hp = {pygame.K_1: 1.0, pygame.K_2: 0.6, pygame.K_3: 0.3}

    while True:
        dt = clock.tick(FPS) / 1000.0

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
                aim_mode = "mouse"
            if event.type == pygame.JOYDEVICEADDED:
                joy = pygame.joystick.Joystick(event.device_index)
                joysticks[joy.get_instance_id()] = joy
            if event.type == pygame.JOYDEVICEREMOVED:
                joysticks.pop(event.instance_id, None)
            if event.type == pygame.JOYBUTTONDOWN:
                if event.button == JOY_BTN_RESTART and state in ("win", "lose"):
                    player, boss, player_bullets, boss_bullets, state = new_game(selected)
            if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                pygame.display.toggle_fullscreen()
            if state == "menu":
                action = menu.handle_event(event)
                if action:
                    kind, value = action
                    if kind == "quit":
                        pygame.quit()
                        sys.exit()
                    selected = value
                    player, boss, player_bullets, boss_bullets, state = new_game(selected)
                continue
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    state = "menu"
                if event.key == pygame.K_r and state in ("win", "lose"):
                    player, boss, player_bullets, boss_bullets, state = new_game(selected)
                if DEBUG_KEYS and state == "playing":
                    if event.key in debug_phase_hp:
                        boss.hp = boss.max_hp * debug_phase_hp[event.key]
                    if event.key == pygame.K_g:
                        god_mode = not god_mode
                        print("God mode:", "ON" if god_mode else "OFF")
                    if event.key == pygame.K_k and hasattr(boss, "debug_skip"):
                        boss.debug_skip()   # Boss 3: kill the current stage

        keys = pygame.key.get_pressed()
        move_x, move_y, shooting, stick_aim = read_input(keys, joysticks)

        # Aim: the right stick wins when it is pushed, otherwise follow the mouse.
        # The mouse direction is recomputed EVERY frame because the player moves too.
        if stick_aim is not None:
            aim_mode = "stick"
            aim_dir = stick_aim
        elif aim_mode == "mouse":
            mx, my = pygame.mouse.get_pos()
            adx, ady = mx - player.x, my - player.y
            alen = math.hypot(adx, ady)
            if alen > 1:
                aim_dir = (adx / alen, ady / alen)

        if state == "playing":
            player.update(dt, move_x, move_y, shooting, aim_dir, player_bullets)
            boss.update(dt, boss_bullets, player)
            life_counter.update(dt, player.lives)

            for b in player_bullets:
                b.update(dt)

            # boss hazards can spawn new hazards (rain), so collect them first
            spawned = []
            for b in boss_bullets:
                b.update(dt, spawned)
            boss_bullets.extend(spawned)

            player_bullets[:] = [b for b in player_bullets if not b.offscreen()]
            boss_bullets[:] = [b for b in boss_bullets if not (b.dead or b.offscreen())]

            # 1) DETECT: the CollisionManager only says who touches whom...
            hits = collisions.detect(player, boss, player_bullets, boss_bullets)

            # 2) ...and the gameplay rules decide the consequences.
            # Player bullets that touch the boss are absorbed; they only hurt while it is vulnerable
            # (boss.take_hit ignores the damage during a phase transition).
            absorbed = {id(b) for b in hits.boss_hit_by}
            for _ in hits.boss_hit_by:
                boss.take_hit(1)
            player_bullets[:] = [b for b in player_bullets if id(b) not in absorbed]

            # The player is hurt by any hazard, or by the boss body if that boss hurts on contact.
            player_hurt = bool(hits.hazards_hitting_player) or (
                hits.player_touches_boss and boss.deals_contact_damage())
            if player_hurt and not god_mode:
                player.take_hit()
            if player.lives <= 0:
                state = "lose"

            if boss.hp <= 0:
                if run_pos is not None and run_pos < len(BOSS_RUSH_ORDER) - 1:
                    run_pos += 1                      # next boss, same player and same lives
                    boss = BOSS_CLASSES[BOSS_RUSH_ORDER[run_pos]]()
                    player_bullets.clear()
                    boss_bullets.clear()
                    player.x, player.y = 150, HEIGHT // 2
                else:
                    state = "win"

        # Drawing
        if state == "menu":
            menu.draw(screen)
        else:
            boss.draw_background(screen)
            boss.draw(screen)
            for b in boss_bullets:
                b.draw(screen)
            if hasattr(boss, "draw_front"):
                boss.draw_front(screen)
            for b in player_bullets:
                b.draw(screen)
            player.draw(screen)
            life_counter.draw(screen, player.lives)

            if SHOW_BOSS_HEALTH_BAR:
                draw_health_bar(screen, boss.hp, boss.max_hp, boss.phase_color(),
                                getattr(boss, "health_ticks", (1 / 3, 2 / 3)))
            if SHOW_HITBOXES:
                collisions.draw_debug(screen, [player, boss], player_bullets, boss_bullets)

            if aim_mode == "mouse":
                draw_crosshair(screen, *pygame.mouse.get_pos())
            else:
                draw_crosshair(screen, player.x + aim_dir[0] * CROSSHAIR_DISTANCE,
                               player.y + aim_dir[1] * CROSSHAIR_DISTANCE)

            title = BOSS_NAMES[selected]
            if run_pos is not None:
                title += f"  {run_pos + 1}/{len(BOSS_RUSH_ORDER)}  {BOSS_NAMES[BOSS_RUSH_ORDER[run_pos]]}"
            screen.blit(font.render(title, True, WHITE), (10, 10))

            if state == "win":
                txt = font.render("VICTORY! Press R to restart", True, WHITE)
                screen.blit(txt, (WIDTH // 2 - txt.get_width() // 2, HEIGHT // 2 - 20))
            elif state == "lose":
                txt = font.render("YOU DIED... Press R to retry", True, WHITE)
                screen.blit(txt, (WIDTH // 2 - txt.get_width() // 2, HEIGHT // 2 - 20))

        pygame.mouse.set_visible(state == "menu")
        pygame.display.flip()


if __name__ == "__main__":
    main()
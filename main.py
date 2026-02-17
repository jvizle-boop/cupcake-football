import math
import random
from pathlib import Path
from array import array
import pygame

SCALE = 1.5
WIDTH, HEIGHT = int(900 * SCALE), int(500 * SCALE)
FPS = 60

FIELD_MARGIN = int(20 * SCALE)
ENDZONE_WIDTH = int(120 * SCALE)
ENDZONE_X = WIDTH - ENDZONE_WIDTH

PLAYER_A_SIZE = int(64 * SCALE * 1.2)
PLAYER_B_W = int(PLAYER_A_SIZE * 1.25)
PLAYER_B_H = int(PLAYER_A_SIZE * 1.25)
PLAYER_B_HITBOX = int(PLAYER_B_W * 0.70)
PLAYER_A_HITBOX = int(40 * SCALE)
PLAYER_A_SPEED = 300.0 * SCALE
PLAYER_B_SPEED = 215.0 * SCALE

GREEN = (31, 139, 58)
ENDZONE_GREEN = (42, 95, 42)
WHITE = (255, 255, 255)
BLUE = (31, 78, 255)
RED = (214, 31, 31)
YELLOW = (255, 235, 59)
SAMPLE_RATE = 44100
B_ANIM_FRAME_MS = 250
POWERUP_SIZE = 24
POWERUP_SPEED_MULT = 5
POWERUP_COLOR = (255, 196, 64)


class Game:
    def __init__(self) -> None:
        pygame.mixer.pre_init(SAMPLE_RATE, -16, 1, 512)
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("AI Football")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("arial", int(52 * SCALE), bold=True)
        self.font_small = pygame.font.SysFont("arial", int(22 * SCALE), bold=True)
        self.sound_on = self.setup_audio()
        self.load_sprites()
        self.load_player_b_sprites()

        self.round_over = False
        self.message = ""
        self.reset_at_ms = 0

        self.a_x = 0.0
        self.a_y = 0.0
        self.level = 1
        self.defender_count = 1
        self.defenders = []
        self.a_is_bitten = False
        self.a_speed_mult = 1.0
        self.powerup_active = False
        self.powerup_rect = pygame.Rect(0, 0, POWERUP_SIZE, POWERUP_SIZE)
        self.reset_positions()

    def load_sprites(self) -> None:
        base_dir = Path(__file__).resolve().parent
        self.a_sprite_full = pygame.transform.smoothscale(
            pygame.image.load(base_dir / "assets" / "cupcakefull.png").convert_alpha(),
            (PLAYER_A_SIZE, PLAYER_A_SIZE),
        )
        self.a_sprite_bitten = pygame.transform.smoothscale(
            pygame.image.load(base_dir / "assets" / "cupcakebitten.png").convert_alpha(),
            (PLAYER_A_SIZE, PLAYER_A_SIZE),
        )
        self.a_w = self.a_sprite_full.get_width()
        self.a_h = self.a_sprite_full.get_height()

    def load_player_b_sprites(self) -> None:
        base_dir = Path(__file__).resolve().parent
        sheet = pygame.image.load(base_dir / "assets" / "fatmanrunningsprite.png").convert_alpha()
        frame_w = sheet.get_width() // 4
        frame_h = sheet.get_height()

        self.b_frames_right = []
        for i in range(4):
            src_rect = pygame.Rect(i * frame_w, 0, frame_w, frame_h)
            raw_frame = pygame.Surface((frame_w, frame_h), pygame.SRCALPHA)
            raw_frame.blit(sheet, (0, 0), src_rect)

            # Trim transparent padding so each frame is based on visible pixels.
            bounds = raw_frame.get_bounding_rect()
            if bounds.width > 0 and bounds.height > 0:
                cropped = raw_frame.subsurface(bounds).copy()
            else:
                cropped = raw_frame

            # Scale the visible content to fit while preserving aspect ratio.
            scale_ratio = min(PLAYER_B_W / cropped.get_width(), PLAYER_B_H / cropped.get_height())
            scaled_w = max(1, int(cropped.get_width() * scale_ratio))
            scaled_h = max(1, int(cropped.get_height() * scale_ratio))
            scaled = pygame.transform.smoothscale(cropped, (scaled_w, scaled_h))

            # Place on a fixed-size transparent canvas to keep anchor points stable.
            frame_canvas = pygame.Surface((PLAYER_B_W, PLAYER_B_H), pygame.SRCALPHA)
            frame_canvas.blit(scaled, ((PLAYER_B_W - scaled_w) // 2, (PLAYER_B_H - scaled_h) // 2))
            self.b_frames_right.append(frame_canvas)

        self.b_frames_left = [pygame.transform.flip(frame, True, False) for frame in self.b_frames_right]

    def setup_audio(self) -> bool:
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            self.touchdown_sound = self.make_tone(880, 0.22, volume=0.5, decay=3.0)
            self.tackled_sound = self.make_tone(220, 0.18, volume=0.55, decay=6.0)
            return True
        except pygame.error:
            self.touchdown_sound = None
            self.tackled_sound = None
            return False

    def make_tone(self, frequency: float, duration: float, volume: float = 0.5, decay: float = 0.0) -> pygame.mixer.Sound:
        sample_count = int(SAMPLE_RATE * duration)
        samples = array("h")
        max_amp = int(32767 * max(0.0, min(volume, 1.0)))
        for i in range(sample_count):
            t = i / SAMPLE_RATE
            envelope = math.exp(-decay * t) if decay > 0 else 1.0
            value = int(max_amp * envelope * math.sin(2.0 * math.pi * frequency * t))
            samples.append(value)
        return pygame.mixer.Sound(buffer=samples.tobytes())

    def reset_positions(self) -> None:
        self.a_x = FIELD_MARGIN + int(40 * SCALE)
        self.a_y = (HEIGHT - self.a_h) / 2

        self.spawn_defenders()

        self.round_over = False
        self.message = ""
        self.reset_at_ms = 0
        self.a_is_bitten = False
        self.a_speed_mult = 1.0
        self.spawn_powerup()

    def spawn_defenders(self) -> None:
        self.defenders = []
        x_base = ENDZONE_X - int(80 * SCALE)
        min_y = FIELD_MARGIN
        max_y = HEIGHT - FIELD_MARGIN - PLAYER_B_H

        if self.defender_count <= 1:
            y_positions = [(HEIGHT - PLAYER_B_H) / 2]
        else:
            step = (max_y - min_y) / (self.defender_count - 1)
            y_positions = [min_y + i * step for i in range(self.defender_count)]

        for i, y in enumerate(y_positions):
            x = x_base + (int(24 * SCALE) if i % 2 else 0)
            x = max(FIELD_MARGIN, min(x, WIDTH - FIELD_MARGIN - PLAYER_B_W))
            self.defenders.append(
                {
                    "x": float(x),
                    "y": float(y),
                    "anim_index": 0,
                    "anim_timer_ms": 0.0,
                    "is_moving": False,
                    "face_left": True,
                }
            )

    def spawn_powerup(self) -> None:
        left = FIELD_MARGIN
        right = ENDZONE_X - POWERUP_SIZE
        top = FIELD_MARGIN
        bottom = HEIGHT - FIELD_MARGIN - POWERUP_SIZE
        self.powerup_rect.x = random.randint(left, max(left, right))
        self.powerup_rect.y = random.randint(top, max(top, bottom))
        self.powerup_active = True

    def run(self) -> None:
        running = True
        while running:
            dt = self.clock.tick(FPS) / 1000.0

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False

            if not self.round_over:
                self.update_player_a(dt)
                self.update_player_b(dt)
                self.check_events()
            else:
                now = pygame.time.get_ticks()
                if now >= self.reset_at_ms:
                    self.reset_positions()

            self.draw()
            pygame.display.flip()

        pygame.quit()

    def update_player_a(self, dt: float) -> None:
        keys = pygame.key.get_pressed()

        dx = 0.0
        dy = 0.0
        if keys[pygame.K_LEFT]:
            dx -= 1.0
        if keys[pygame.K_RIGHT]:
            dx += 1.0
        if keys[pygame.K_UP]:
            dy -= 1.0
        if keys[pygame.K_DOWN]:
            dy += 1.0

        if dx != 0.0 or dy != 0.0:
            mag = math.hypot(dx, dy)
            dx /= mag
            dy /= mag
            speed = PLAYER_A_SPEED * self.a_speed_mult
            self.a_x += dx * speed * dt
            self.a_y += dy * speed * dt

        self.a_x = max(FIELD_MARGIN, min(self.a_x, WIDTH - FIELD_MARGIN - self.a_w))
        self.a_y = max(FIELD_MARGIN, min(self.a_y, HEIGHT - FIELD_MARGIN - self.a_h))

    def update_player_b(self, dt: float) -> None:
        ax_center = self.a_x + self.a_w / 2
        ay_center = self.a_y + self.a_h / 2
        for defender in self.defenders:
            bx_center = defender["x"] + PLAYER_B_W / 2
            by_center = defender["y"] + PLAYER_B_H / 2

            dx = ax_center - bx_center
            dy = ay_center - by_center
            dist = math.hypot(dx, dy)
            if dist > 0:
                dx /= dist
                dy /= dist
                defender["x"] += dx * PLAYER_B_SPEED * dt
                defender["y"] += dy * PLAYER_B_SPEED * dt
                defender["face_left"] = dx < 0

            defender["x"] = max(FIELD_MARGIN, min(defender["x"], WIDTH - FIELD_MARGIN - PLAYER_B_W))
            defender["y"] = max(FIELD_MARGIN, min(defender["y"], HEIGHT - FIELD_MARGIN - PLAYER_B_H))
            defender["is_moving"] = dist > 0.5
            self.update_player_b_animation(defender, dt)

    def update_player_b_animation(self, defender: dict, dt: float) -> None:
        if not defender["is_moving"]:
            defender["anim_index"] = 0
            defender["anim_timer_ms"] = 0.0
            return

        defender["anim_timer_ms"] += dt * 1000.0
        while defender["anim_timer_ms"] >= B_ANIM_FRAME_MS:
            defender["anim_timer_ms"] -= B_ANIM_FRAME_MS
            defender["anim_index"] = (defender["anim_index"] + 1) % len(self.b_frames_right)

    def check_events(self) -> None:
        self.check_powerup_collection()

        if self.a_x + self.a_w >= ENDZONE_X:
            self.end_round("TOUCHDOWN", 1200)
            return

        if self.is_collision():
            self.end_round("TACKLED", 1000)

    def check_powerup_collection(self) -> None:
        if not self.powerup_active:
            return

        a_hitbox = pygame.Rect(
            int(self.a_x + (self.a_w - PLAYER_A_HITBOX) / 2),
            int(self.a_y + (self.a_h - PLAYER_A_HITBOX) / 2),
            PLAYER_A_HITBOX,
            PLAYER_A_HITBOX,
        )
        if a_hitbox.colliderect(self.powerup_rect):
            self.powerup_active = False
            self.a_speed_mult = POWERUP_SPEED_MULT

    def is_collision(self) -> bool:
        a_hitbox_x = self.a_x + (self.a_w - PLAYER_A_HITBOX) / 2
        a_hitbox_y = self.a_y + (self.a_h - PLAYER_A_HITBOX) / 2
        for defender in self.defenders:
            b_hitbox_x = defender["x"] + (PLAYER_B_W - PLAYER_B_HITBOX) / 2
            b_hitbox_y = defender["y"] + (PLAYER_B_H - PLAYER_B_HITBOX) / 2
            if (
                a_hitbox_x < b_hitbox_x + PLAYER_B_HITBOX
                and a_hitbox_x + PLAYER_A_HITBOX > b_hitbox_x
                and a_hitbox_y < b_hitbox_y + PLAYER_B_HITBOX
                and a_hitbox_y + PLAYER_A_HITBOX > b_hitbox_y
            ):
                return True
        return False

    def end_round(self, text: str, delay_ms: int) -> None:
        self.round_over = True
        self.message = text
        self.reset_at_ms = pygame.time.get_ticks() + delay_ms
        self.a_is_bitten = (text == "TACKLED")
        if text == "TOUCHDOWN":
            self.level += 1
            self.defender_count += 1
        for defender in self.defenders:
            defender["is_moving"] = False
        if self.sound_on:
            if text == "TOUCHDOWN" and self.touchdown_sound is not None:
                self.touchdown_sound.play()
            elif text == "TACKLED" and self.tackled_sound is not None:
                self.tackled_sound.play()

    def draw(self) -> None:
        self.screen.fill(GREEN)

        pygame.draw.rect(
            self.screen,
            ENDZONE_GREEN,
            (ENDZONE_X, FIELD_MARGIN, WIDTH - FIELD_MARGIN - ENDZONE_X, HEIGHT - 2 * FIELD_MARGIN),
        )

        pygame.draw.rect(
            self.screen,
            WHITE,
            (FIELD_MARGIN, FIELD_MARGIN, WIDTH - 2 * FIELD_MARGIN, HEIGHT - 2 * FIELD_MARGIN),
            width=3,
        )

        field_left = FIELD_MARGIN
        playable_right = ENDZONE_X
        spacing = (playable_right - field_left) / 10
        for i in range(1, 10):
            x = int(field_left + i * spacing)
            pygame.draw.line(self.screen, WHITE, (x, FIELD_MARGIN), (x, HEIGHT - FIELD_MARGIN), width=2)

        label = self.font_small.render("END ZONE", True, WHITE)
        label = pygame.transform.rotate(label, 90)
        label_rect = label.get_rect(center=(ENDZONE_X + (WIDTH - FIELD_MARGIN - ENDZONE_X) // 2, HEIGHT // 2))
        self.screen.blit(label, label_rect)

        a_sprite = self.a_sprite_bitten if self.a_is_bitten else self.a_sprite_full
        self.screen.blit(a_sprite, (int(self.a_x), int(self.a_y)))
        for defender in self.defenders:
            b_frames = self.b_frames_left if defender["face_left"] else self.b_frames_right
            self.screen.blit(b_frames[defender["anim_index"]], (int(defender["x"]), int(defender["y"])))

        if self.powerup_active:
            pygame.draw.rect(self.screen, POWERUP_COLOR, self.powerup_rect, border_radius=5)
            pygame.draw.rect(self.screen, WHITE, self.powerup_rect, width=2, border_radius=5)
            cx, cy = self.powerup_rect.center
            arm = 7
            pygame.draw.line(self.screen, WHITE, (cx - arm, cy), (cx + arm, cy), width=3)
            pygame.draw.line(self.screen, WHITE, (cx, cy - arm), (cx, cy + arm), width=3)

        debug = self.font_small.render(f"bitten={self.a_is_bitten}", True, WHITE)
        self.screen.blit(debug, (FIELD_MARGIN + 4, FIELD_MARGIN + 4))
        level_text = self.font_small.render(f"Level {self.level}", True, WHITE)
        self.screen.blit(level_text, (WIDTH - FIELD_MARGIN - level_text.get_width(), FIELD_MARGIN + 4))

        if self.round_over and self.message:
            msg = self.font.render(self.message, True, YELLOW)
            rect = msg.get_rect(center=(WIDTH // 2, HEIGHT // 2))
            self.screen.blit(msg, rect)


def main() -> None:
    Game().run()


if __name__ == "__main__":
    main()

import math
from array import array
import pygame

WIDTH, HEIGHT = 900, 500
FPS = 60

FIELD_MARGIN = 20
ENDZONE_WIDTH = 120
ENDZONE_X = WIDTH - ENDZONE_WIDTH

PLAYER_W, PLAYER_H = 24, 24
PLAYER_A_SPEED = 270.0
PLAYER_B_SPEED = 215.0

GREEN = (31, 139, 58)
ENDZONE_GREEN = (42, 95, 42)
WHITE = (255, 255, 255)
BLUE = (31, 78, 255)
RED = (214, 31, 31)
YELLOW = (255, 235, 59)
SAMPLE_RATE = 44100


class Game:
    def __init__(self) -> None:
        pygame.mixer.pre_init(SAMPLE_RATE, -16, 1, 512)
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("AI Football")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("arial", 52, bold=True)
        self.sound_on = self.setup_audio()

        self.round_over = False
        self.message = ""
        self.reset_at_ms = 0

        self.a_x = 0.0
        self.a_y = 0.0
        self.b_x = 0.0
        self.b_y = 0.0
        self.reset_positions()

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
        self.a_x = FIELD_MARGIN + 40
        self.a_y = (HEIGHT - PLAYER_H) / 2

        self.b_x = ENDZONE_X - 80
        self.b_y = (HEIGHT - PLAYER_H) / 2

        self.round_over = False
        self.message = ""
        self.reset_at_ms = 0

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
            self.a_x += dx * PLAYER_A_SPEED * dt
            self.a_y += dy * PLAYER_A_SPEED * dt

        self.a_x = max(FIELD_MARGIN, min(self.a_x, WIDTH - FIELD_MARGIN - PLAYER_W))
        self.a_y = max(FIELD_MARGIN, min(self.a_y, HEIGHT - FIELD_MARGIN - PLAYER_H))

    def update_player_b(self, dt: float) -> None:
        ax_center = self.a_x + PLAYER_W / 2
        ay_center = self.a_y + PLAYER_H / 2
        bx_center = self.b_x + PLAYER_W / 2
        by_center = self.b_y + PLAYER_H / 2

        dx = ax_center - bx_center
        dy = ay_center - by_center
        dist = math.hypot(dx, dy)
        if dist > 0:
            dx /= dist
            dy /= dist
            self.b_x += dx * PLAYER_B_SPEED * dt
            self.b_y += dy * PLAYER_B_SPEED * dt

        self.b_x = max(FIELD_MARGIN, min(self.b_x, WIDTH - FIELD_MARGIN - PLAYER_W))
        self.b_y = max(FIELD_MARGIN, min(self.b_y, HEIGHT - FIELD_MARGIN - PLAYER_H))

    def check_events(self) -> None:
        if self.a_x + PLAYER_W >= ENDZONE_X:
            self.end_round("TOUCHDOWN", 1200)
            return

        if self.is_collision():
            self.end_round("TACKLED", 1000)

    def is_collision(self) -> bool:
        return (
            self.a_x < self.b_x + PLAYER_W
            and self.a_x + PLAYER_W > self.b_x
            and self.a_y < self.b_y + PLAYER_H
            and self.a_y + PLAYER_H > self.b_y
        )

    def end_round(self, text: str, delay_ms: int) -> None:
        self.round_over = True
        self.message = text
        self.reset_at_ms = pygame.time.get_ticks() + delay_ms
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

        font_small = pygame.font.SysFont("arial", 22, bold=True)
        label = font_small.render("END ZONE", True, WHITE)
        label = pygame.transform.rotate(label, 90)
        label_rect = label.get_rect(center=(ENDZONE_X + (WIDTH - FIELD_MARGIN - ENDZONE_X) // 2, HEIGHT // 2))
        self.screen.blit(label, label_rect)

        pygame.draw.rect(self.screen, BLUE, (int(self.a_x), int(self.a_y), PLAYER_W, PLAYER_H))
        pygame.draw.rect(self.screen, RED, (int(self.b_x), int(self.b_y), PLAYER_W, PLAYER_H))

        if self.round_over and self.message:
            msg = self.font.render(self.message, True, YELLOW)
            rect = msg.get_rect(center=(WIDTH // 2, HEIGHT // 2))
            self.screen.blit(msg, rect)


def main() -> None:
    Game().run()


if __name__ == "__main__":
    main()

import os
import pygame
import random
import sys
from collections import deque

#pip install pygame opencv-python numpy

# --- Setup ---
pygame.init()
FONT_SIZE = 20

# ===== CONFIG =====
BORDERLESS = True          # True => remove OS titlebar (pygame.NOFRAME)
TOP_BAR_HEIGHT = 28        # height in pixels for a custom top "blend" bar (if used)
TOP_BAR_ALPHA = 200        # 0..255; 255 = fully opaque black, lower = more transparent
# ===================

# Characters for rain (kept)
chars = "abcdefghijklmnopqrstuvwxyz0123456789@#$%^&*()カタカナタテトナサシスセソハヒフヘホマミムメモヤユヨラリルレロワヲンガギグゲゴザジズゼゾダヂヅデドバビブアイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン"

# Katakana-only pool for flicker effect (useful to force "Japanese" appearance)
KATAKANA_POOL = "".join([c for c in chars if ord(c) >= 0x30A0 and ord(c) <= 0x30FF])
if not KATAKANA_POOL:
    # fallback small subset if above slicing didn't catch them
    KATAKANA_POOL = "カキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン"

# Wake-up sequence texts and default timings (ms)
WAKE_LINES = [
    "Wake up, Neo...",
    "The Matrix has you...",
    "Follow the white rabbit.",
    "Knock, knock, Neo."
]

# decrypt effect timing settings (tweak these)
CHAR_REVEAL_MS = 500      # time allocated to "reveal" each character (flicker -> settle)
FLICKER_MS = 50           # flicker update interval while a char is decrypting
PAUSE_AFTER_LINE_MS = 300 # pause after full line revealed before the drop
DROP_DURATION = 500       # how long the drop animation lasts (ms)
DROP_PIXELS = 80          # how many pixels the line "drops" visually
FPS = 30

# Global state holders (will be set in init_display)
WIDTH = 800
HEIGHT = 600
columns = 0
rows = 0
screen = None
font = None
big_font = None

def init_display(fullscreen=True):
    global WIDTH, HEIGHT, screen, font, big_font, columns, rows, fade_surf, top_bar_surf, columns_state

    flags = 0
    if fullscreen:
        flags |= pygame.FULLSCREEN
    if BORDERLESS:
        flags |= pygame.NOFRAME

    screen = pygame.display.set_mode((0, 0) if fullscreen else (WIDTH, HEIGHT), flags)
    WIDTH, HEIGHT = screen.get_size()

    font = pygame.font.SysFont("MS Gothic", FONT_SIZE, bold=True)
    big_font = pygame.font.SysFont("MS Gothic", max(28, FONT_SIZE * 3), bold=True)

    # compute columns & rows for the matrix
    columns = max(1, WIDTH // FONT_SIZE)
    rows = max(1, HEIGHT // FONT_SIZE)

    # recreate surfaces sized to new resolution
    fade_surf = pygame.Surface((WIDTH, HEIGHT), flags=pygame.SRCALPHA)
    top_bar_surf = pygame.Surface((WIDTH, TOP_BAR_HEIGHT), flags=pygame.SRCALPHA)
    top_bar_surf.fill((0, 0, 0, TOP_BAR_ALPHA))

    # (re)create columns state
    columns_state = [Column(i) for i in range(columns)]

    pygame.display.set_caption("Matrix Rain - Strings (fullscreen)")

class Column:
    def __init__(self, col_index):
        self.col_index = col_index
        self.reset(initial=True)

    def reset(self, initial=False):
        self.head = random.randint(-rows, 0) if initial else random.randint(-rows//2, 0)
        self.length = random.randint(5, min(30, rows))
        self.trail = deque([random.choice(chars) for _ in range(self.length)], maxlen=self.length)
        self.speed = random.choice([1, 1, 1, 2, 2, 3])
        self.frame_count = 0
        self.shimmer_chance = 0.08

    def step(self):
        self.frame_count += 1
        for i in range(len(self.trail)):
            if random.random() < self.shimmer_chance:
                self.trail[i] = random.choice(chars)

        if self.frame_count >= self.speed:
            self.frame_count = 0
            self.trail.appendleft(random.choice(chars))
            self.head += 1
            if self.head - self.length > rows or random.random() > 0.995:
                self.reset(initial=False)

# initialize display (fullscreen)
init_display(fullscreen=True)

clock = pygame.time.Clock()

# Sequence control variables for decrypt typing
wake_sequence = False
seq_line_index = 0          # which WAKE_LINES index we are on
seq_char_index = 0          # which char position currently being decrypted/locked
seq_char_start = 0          # timestamp when current char reveal started
seq_last_flicker = 0        # last timestamp we switched a flicker glyph
locked_chars = []           # list of locked characters for the current line
line_reveal_done_time = 0   # when the full line has finished revealing (for pause/drop)
dropping = False            # whether we are in the drop animation for the current line
drop_start_time = 0

running = True
while running:
    now = pygame.time.get_ticks()
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                running = False
            if event.key == pygame.K_SPACE and not wake_sequence:
                # start the wake-up decrypt sequence
                wake_sequence = True
                seq_line_index = 0
                seq_char_index = 0
                seq_char_start = now
                seq_last_flicker = now
                locked_chars = []
                line_reveal_done_time = 0
                dropping = False
                drop_start_time = 0

    if wake_sequence:
        screen.fill((0, 0, 0))  # black background for the sequence
        if seq_line_index >= len(WAKE_LINES):
            # done with all lines -> exit sequence and re-init display (resets columns)
            wake_sequence = False
            init_display(fullscreen=True)
        else:
            target = WAKE_LINES[seq_line_index]
            # Build a string to render: locked chars + current flicker char + remaining placeholders
            # Update flicker (random katakana) periodically while current char is decrypting
            elapsed_for_char = now - seq_char_start
            # if we haven't locked the current char yet:
            if seq_char_index < len(target):
                # flicker updates
                if now - seq_last_flicker >= FLICKER_MS:
                    seq_last_flicker = now

                # If elapsed_for_char exceeded CHAR_REVEAL_MS, lock the char
                if elapsed_for_char >= CHAR_REVEAL_MS:
                    # lock the next character (final char is the target char)
                    locked_chars.append(target[seq_char_index])
                    seq_char_index += 1
                    seq_char_start = now
                    seq_last_flicker = now
                    # if we finished the whole line, mark reveal done time to start pause/drop
                    if seq_char_index >= len(target):
                        line_reveal_done_time = now
                        dropping = False
                        drop_start_time = 0
                # Construct displayed string with flicker for the currently decrypting char
                display_chars = []
                # locked portion
                display_chars.extend(locked_chars)
                # current flicker char (if still decrypting)
                if seq_char_index < len(target):
                    # pick a katakana char for flicker
                    flick_char = random.choice(KATAKANA_POOL)
                    display_chars.append(flick_char)
                    # rest placeholders (space)
                    for _ in range(len(target) - seq_char_index - 1):
                        display_chars.append(" ")
                display_text = "".join(display_chars)
                # Render the display_text with a mix of locked color and flicker color
                # We'll render per-character so locked ones can be white and flicker in green
                x_center = WIDTH // 2
                y_center = HEIGHT // 2
                # calculate total width
                glyphs = []
                total_w = 0
                for i, ch in enumerate(display_text):
                    surf = big_font.render(ch, True, (255, 255, 255) if i < len(locked_chars) else (0, 255, 180))
                    glyphs.append((surf, surf.get_rect()))
                    total_w += glyphs[-1][1].width
                # blit them centered
                start_x = x_center - total_w // 2
                cur_x = start_x
                for i, (surf, rect) in enumerate(glyphs):
                    rect.topleft = (cur_x, y_center - rect.height // 2)
                    screen.blit(surf, rect)
                    cur_x += rect.width
            else:
                # entire line locked (fully revealed). animate drop after a short pause
                since_reveal = now - line_reveal_done_time
                if not dropping and since_reveal >= PAUSE_AFTER_LINE_MS:
                    dropping = True
                    drop_start_time = now
                if not dropping:
                    # simply render the final line (white)
                    txt_surf = big_font.render(target, True, (255, 255, 255))
                    txt_rect = txt_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2))
                    screen.blit(txt_surf, txt_rect)
                else:
                    # dropping animation
                    t = now - drop_start_time
                    if t >= DROP_DURATION:
                        # finished drop: move to next line
                        # (we let it finish fully at DROP_PIXELS offset)
                        seq_line_index += 1
                        seq_char_index = 0
                        seq_char_start = now
                        seq_last_flicker = now
                        locked_chars = []
                        line_reveal_done_time = 0
                        dropping = False
                        drop_start_time = 0
                    else:
                        # ease-out motion for drop (simple quadratic easing)
                        frac = t / DROP_DURATION
                        ease = 1 - (1 - frac) * (1 - frac)
                        offset_y = int(DROP_PIXELS * ease)
                        txt_surf = big_font.render(target, True, (255, 255, 255))
                        txt_rect = txt_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2 + offset_y))
                        screen.blit(txt_surf, txt_rect)

    else:
        # Matrix rain rendering
        fade_surf.fill((0, 0, 0, 30))
        screen.blit(fade_surf, (0, 0))

        for i, col in enumerate(columns_state):
            col.step()
            x = i * FONT_SIZE
            for j, ch in enumerate(col.trail):
                y = (col.head - j) * FONT_SIZE
                if -FONT_SIZE < y < HEIGHT:
                    intensity = max(40, min(255, int(255 - (j / max(1, col.length)) * 200)))
                    color = (0, intensity, max(0, intensity // 3))
                    text = font.render(ch, True, color)
                    screen.blit(text, (x, y))

        if not BORDERLESS:
            screen.blit(top_bar_surf, (0, 0))

    pygame.display.flip()
    clock.tick(FPS)

pygame.quit()
sys.exit()

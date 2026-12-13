import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageEnhance, ImageTk

try:
    import cv2  # type: ignore
except Exception:
    cv2 = None


def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


BASE_DIR = get_base_dir()
APPS_CONFIG_PATH = BASE_DIR / "apps.json"
ACHIEVEMENTS_DIR = BASE_DIR / "achievements"
ACHIEVEMENTS_FILE = ACHIEVEMENTS_DIR / "unlocked.json"
DEFAULT_SECRET_DURATION_MS = 36000

ctk.set_appearance_mode("Dark")

BG_BLACK = "#000000"
PANEL_BLACK = "#050607"
CARD_BLACK = "#090b0d"
SOON_CARD_BLACK = "#060709"
ROW_BLACK = "#040506"
BORDER_DARK = "#1a2127"

GREEN_MAIN = "#16a34a"
GREEN_HOVER = "#15803d"
GREEN_TEXT = "#4ade80"
PURPLE_MAIN = "#9333ea"
PURPLE_HOVER = "#7e22ce"
PURPLE_TEXT = "#c084fc"
AMBER_ACTIVE = "#d97706"
AMBER_HOVER = "#b45309"
RED_KILL = "#b91c1c"
RED_KILL_HOVER = "#991b1b"


def resolve_asset(rel_or_name: str | Path | None) -> Path | None:
    if not rel_or_name:
        return None
    p = Path(rel_or_name)
    if p.is_absolute():
        return p.resolve() if p.exists() else None

    candidates: list[Path] = [
        BASE_DIR / p,
        BASE_DIR / p.name,
        BASE_DIR / "assets" / p,
        BASE_DIR / "assets" / p.name,
        BASE_DIR / "creators" / p.name,
        BASE_DIR / "apps" / p.name,
        BASE_DIR.parent / p,
        BASE_DIR.parent / p.name,
    ]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        mp = Path(meipass)
        candidates.extend([
            mp / p,
            mp / p.name,
            mp / "assets" / p.name,
            mp / "creators" / p.name,
        ])

    seen: set[str] = set()
    for c in candidates:
        key = str(c).lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            if c.is_file():
                return c.resolve()
        except OSError:
            continue
    return None


def _find_ffplay() -> str | None:
    found = shutil.which("ffplay")
    if found:
        return found
    for cand in (
        BASE_DIR / "ffplay.exe",
        BASE_DIR / "ffmpeg" / "ffplay.exe",
        BASE_DIR / "bin" / "ffplay.exe",
        Path(r"D:\HUB\ffplay.exe"),
        Path(r"D:\HUB\ffmpeg\ffplay.exe"),
    ):
        if cand.exists():
            return str(cand.resolve())
    return None


def _find_ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for cand in (
        BASE_DIR / "ffmpeg.exe",
        BASE_DIR / "ffmpeg" / "ffmpeg.exe",
        BASE_DIR / "bin" / "ffmpeg.exe",
        Path(r"D:\HUB\ffmpeg.exe"),
        Path(r"D:\HUB\ffmpeg\ffmpeg.exe"),
    ):
        if cand.exists():
            return str(cand.resolve())
    return None


def _find_splash_video() -> Path | None:
    for cand in ("1213.mp4", "assets/1213.mp4"):
        p = resolve_asset(cand)
        if p:
            return p
    d_hub = Path(r"D:\HUB\1213.mp4")
    return d_hub.resolve() if d_hub.is_file() else None


def _find_gift_video(app_data: dict | None = None) -> Path | None:
    if isinstance(app_data, dict):
        custom_vid = app_data.get("gift_video") or app_data.get("video")
        p = resolve_asset(custom_vid)
        if p:
            return p

    for cand in (
        "LOL.mp4",
        "assets/LOL.mp4",
        "gift.mp4",
        "gift_anim.mp4",
        "present.mp4",
        "assets/gift.mp4",
    ):
        p = resolve_asset(cand)
        if p:
            return p

    if BASE_DIR.exists() and BASE_DIR.is_dir():
        for child in BASE_DIR.iterdir():
            if child.is_file() and child.suffix.lower() == ".mp4":
                low = child.name.lower()
                if child.name.upper() not in {"1213.MP4", "SECRET.MP4"} and (
                    "lol" in low or "gift" in low or "present" in low
                ):
                    return child.resolve()
    return None


def _find_secret_video() -> Path | None:
    for cand in ("SECRET.mp4", "secret.mp4", "assets/SECRET.mp4", "assets/secret.mp4"):
        p = resolve_asset(cand)
        if p:
            return p

    for folder in (BASE_DIR, BASE_DIR.parent, Path(r"D:\HUB")):
        if folder.exists() and folder.is_dir():
            for child in folder.iterdir():
                if child.is_file() and child.suffix.lower() == ".mp4":
                    if "secret" in child.name.lower():
                        return child.resolve()
    return None


def _try_open_cv2_capture(video_path: Path):
    """Пробует открыть видео через cv2 и убедиться, что читается хотя бы первый кадр."""
    if cv2 is None or not video_path.exists():
        return None
    try:
        cap = cv2.VideoCapture(os.fspath(video_path))
        if cap.isOpened():
            ok, frame = cap.read()
            if ok and frame is not None and getattr(frame, "size", 0) > 0:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                return cap
        cap.release()
    except Exception:
        pass
    return None


def _reencode_for_cv2(video_path: Path) -> Path | None:
    """Если исходный mp4 не читается cv2 в сборке, перекодирует его в стандартный H.264 во временную папку."""
    ffmpeg_exe = _find_ffmpeg()
    if not ffmpeg_exe or not video_path.exists():
        return None
    try:
        tmp_dir = Path(tempfile.gettempdir()) / "susler_hub_cache"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        out_path = tmp_dir / f"cv2_{video_path.stem}.mp4"
        if out_path.exists() and out_path.stat().st_size > 1024:
            return out_path
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        res = subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-i",
                os.fspath(video_path),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "ultrafast",
                "-crf",
                "23",
                "-an",
                os.fspath(out_path),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
            timeout=25,
        )
        if res.returncode == 0 and out_path.exists() and out_path.stat().st_size > 1024:
            return out_path
    except Exception:
        pass
    return None


def _get_video_duration_ms(video_path: Path | None) -> int:
    if cv2 is not None and video_path and video_path.exists():
        try:
            cap = cv2.VideoCapture(os.fspath(video_path))
            if cap.isOpened():
                fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
                frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
                cap.release()
                if fps > 1.0 and frames > 1.0:
                    dur_ms = int(round((frames / fps) * 1000.0))
                    if 5000 <= dur_ms <= 180000:
                        return dur_ms
        except Exception:
            pass
    return DEFAULT_SECRET_DURATION_MS


def _find_achievement_sound() -> Path | None:
    for cand in (
        "steam_achievement.mp3",
        "achievement.mp3",
        "assets/steam_achievement.mp3",
        "assets/achievement.mp3",
    ):
        p = resolve_asset(cand)
        if p:
            return p
    return None


def _render_scaled_photo(frame, cw: int, ch: int, last_size: tuple, cached_scale: float):
    fh, fw = frame.shape[:2]
    scale = cached_scale
    if fw > 0 and fh > 0:
        key = (cw, ch, fw, fh)
        if key != last_size:
            last_size = key
            scale = min(cw / fw, ch / fh)
        nw = max(int(round(fw * scale)), 1)
        nh = max(int(round(fh * scale)), 1)
        if (nw, nh) != (fw, fh):
            interp = cv2.INTER_AREA if nw < fw else cv2.INTER_NEAREST
            frame = cv2.resize(frame, (nw, nh), interpolation=interp)

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    photo = ImageTk.PhotoImage(Image.fromarray(rgb))
    return photo, last_size, scale


def _play_splash_screen():
    """Показывает 2-секундную заставку при старте хаба."""
    splash = tk.Tk()
    splash.title("2TEAM2")
    splash.configure(bg=BG_BLACK)
    splash.overrideredirect(True)

    w, h = 760, 420
    sw = splash.winfo_screenwidth()
    sh = splash.winfo_screenheight()
    x = max((sw - w) // 2, 0)
    y = max((sh - h) // 2, 0)
    splash.geometry(f"{w}x{h}+{x}+{y}")

    video_path = _find_splash_video()
    ffplay_exe = _find_ffplay()
    ff_proc: subprocess.Popen | None = None

    if video_path and ffplay_exe:
        try:
            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            ff_proc = subprocess.Popen(
                [ffplay_exe, "-nodisp", "-autoexit", "-loglevel", "quiet", os.fspath(video_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
        except Exception:
            ff_proc = None

    cap = _try_open_cv2_capture(video_path) if video_path else None

    canvas = tk.Canvas(splash, width=w, height=h, bg=BG_BLACK, highlightthickness=0, bd=0)
    canvas.pack(fill="both", expand=True)

    if cap is not None and cv2 is not None:
        raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        fps = raw_fps if 10.0 <= raw_fps <= 144.0 else 60.0
        start_t = time.perf_counter()
        frame_idx = 0
        last_size = (0, 0)
        cached_scale = 1.0
        photo_holder: dict[str, ImageTk.PhotoImage | None] = {"img": None}
        img_item = canvas.create_image(w // 2, h // 2, anchor="center")

        def next_frame():
            nonlocal frame_idx, last_size, cached_scale
            target_idx = int((time.perf_counter() - start_t) * fps)
            skips = 0
            while frame_idx < target_idx and skips < 8:
                if not cap.grab():
                    finish()
                    return
                frame_idx += 1
                skips += 1

            ok, frame = cap.read()
            if not ok or frame is None:
                finish()
                return
            frame_idx += 1

            t_draw = time.perf_counter()
            tk_img, last_size, cached_scale = _render_scaled_photo(
                frame, w, h, last_size, cached_scale
            )
            photo_holder["img"] = tk_img
            canvas.itemconfigure(img_item, image=tk_img)

            draw_ms = (time.perf_counter() - t_draw) * 1000.0
            delay = max(1, int(round((1000.0 / fps) - draw_ms)))
            splash.after(delay, next_frame)

        def finish():
            try:
                cap.release()
            except Exception:
                pass
            if ff_proc and ff_proc.poll() is None:
                try:
                    ff_proc.terminate()
                except Exception:
                    pass
            try:
                splash.destroy()
            except Exception:
                pass

        splash.after(2100, finish)
        splash.after(10, next_frame)
        splash.mainloop()
        return

    canvas.create_text(
        w // 2,
        h // 2,
        text="2TEAM2",
        fill="#22c55e",
        font=("Arial", 54, "bold italic"),
    )

    def close_splash():
        if ff_proc and ff_proc.poll() is None:
            try:
                ff_proc.terminate()
            except Exception:
                pass
        try:
            splash.destroy()
        except Exception:
            pass

    splash.after(2000, close_splash)
    splash.mainloop()


class SoundPlayer:
    """Проигрывает короткие звуки (ачивка) через pygame или winmm."""

    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self._pygame = None
        try:
            import pygame  # type: ignore

            if not pygame.mixer.get_init():
                pygame.mixer.init()
            self._pygame = pygame
        except Exception:
            self._pygame = None

    def play_sfx(self, path: Path | None, volume: float = 0.85):
        if not path or not path.exists():
            return

        if self._pygame is not None:
            try:
                snd = self._pygame.mixer.Sound(os.fspath(path))
                snd.set_volume(max(0.0, min(1.0, volume)))
                snd.play()
                return
            except Exception:
                pass

        if sys.platform == "win32":
            try:
                alias = "susler_ach_sfx"
                winmm = ctypes.windll.winmm
                winmm.mciSendStringW(f"close {alias}", None, 0, None)
                winmm.mciSendStringW(f'open "{path}" type mpegvideo alias {alias}', None, 0, None)
                vol_mci = max(0, min(1000, int(round(volume * 1000))))
                winmm.mciSendStringW(f"setaudio {alias} volume to {vol_mci}", None, 0, None)
                winmm.mciSendStringW(f"play {alias}", None, 0, None)
            except Exception:
                pass


class HubRadioController:
    """Радио хаба (только A Violent Night) с режимом Sound type: Passive / Active."""

    PASSIVE_VOLUME = 0.16
    ACTIVE_VOLUME = 0.78

    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.normal_track: Path | None = self._find_track(
            [
                "(Official) Tower Defense Simulator OST - A Violent Night.mp3",
                "A Violent Night.mp3",
            ],
            fallback_keyword="violent night",
        )

        self.radio_on: bool = False
        self.suppressed_for_secret: bool = False
        self.sound_type: str = "Passive"
        self.volume: float = self.PASSIVE_VOLUME

        self._ffplay_path: str | None = _find_ffplay()
        self._ffplay_proc: subprocess.Popen | None = None
        self._pygame_mixer = None
        self._winmm_alias = "susler_hub_radio"
        self._winmm_ready = False

        self._init_pygame()

    def _find_track(self, exact_names: list[str], fallback_keyword: str) -> Path | None:
        search_dirs = [
            self.base_dir,
            self.base_dir / "music",
            self.base_dir / "assets",
            self.base_dir / "assets" / "music",
            self.base_dir.parent,
            Path(r"D:\HUB"),
        ]
        for folder in search_dirs:
            if not folder.exists() or not folder.is_dir():
                continue
            for name in exact_names:
                p = folder / name
                if p.is_file():
                    return p.resolve()
        for folder in search_dirs:
            if not folder.exists() or not folder.is_dir():
                continue
            for child in folder.iterdir():
                if child.is_file() and child.suffix.lower() in {".mp3", ".wav", ".ogg"}:
                    if fallback_keyword in child.name.lower():
                        return child.resolve()
        return None

    def _init_pygame(self):
        try:
            import pygame  # type: ignore

            if not pygame.mixer.get_init():
                pygame.mixer.init()
            self._pygame_mixer = pygame.mixer
        except Exception:
            self._pygame_mixer = None

    def active_track(self) -> Path | None:
        return self.normal_track

    def current_label(self) -> str:
        if self.suppressed_for_secret:
            return "SECRET.mp4 audio"
        track = self.active_track()
        if not self.radio_on:
            return "Radio OFF"
        if track is None:
            return "MP3 не найден в корне"
        return track.name

    def _stop_audio(self):
        if self._ffplay_proc is not None:
            if self._ffplay_proc.poll() is None:
                try:
                    self._ffplay_proc.terminate()
                    self._ffplay_proc.wait(timeout=1)
                except Exception:
                    try:
                        self._ffplay_proc.kill()
                    except Exception:
                        pass
            self._ffplay_proc = None

        if self._pygame_mixer is not None:
            try:
                self._pygame_mixer.music.stop()
            except Exception:
                pass

        if sys.platform == "win32" and self._winmm_ready:
            try:
                winmm = ctypes.windll.winmm
                winmm.mciSendStringW(f"stop {self._winmm_alias}", None, 0, None)
                winmm.mciSendStringW(f"close {self._winmm_alias}", None, 0, None)
            except Exception:
                pass
            self._winmm_ready = False

    def _start_audio(self, track: Path) -> bool:
        self._stop_audio()

        if self._pygame_mixer is not None:
            try:
                self._pygame_mixer.music.load(os.fspath(track))
                self._pygame_mixer.music.set_volume(self.volume)
                self._pygame_mixer.music.play(-1)
                return True
            except Exception:
                pass

        if self._ffplay_path:
            try:
                vol_0_100 = max(0, min(100, int(round(self.volume * 100))))
                flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                self._ffplay_proc = subprocess.Popen(
                    [
                        self._ffplay_path,
                        "-nodisp",
                        "-loop",
                        "0",
                        "-volume",
                        str(vol_0_100),
                        "-loglevel",
                        "quiet",
                        os.fspath(track),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=flags,
                )
                return True
            except Exception:
                self._ffplay_proc = None

        if sys.platform == "win32":
            try:
                winmm = ctypes.windll.winmm
                cmd_open = f'open "{track}" type mpegvideo alias {self._winmm_alias}'
                if winmm.mciSendStringW(cmd_open, None, 0, None) == 0:
                    vol_mci = max(0, min(1000, int(round(self.volume * 1000))))
                    winmm.mciSendStringW(
                        f"setaudio {self._winmm_alias} volume to {vol_mci}",
                        None,
                        0,
                        None,
                    )
                    winmm.mciSendStringW(
                        f"play {self._winmm_alias} repeat", None, 0, None
                    )
                    self._winmm_ready = True
                    return True
            except Exception:
                pass

        return False

    def apply_state(self):
        if not self.radio_on or self.suppressed_for_secret:
            self._stop_audio()
            return
        track = self.active_track()
        if track is not None:
            self._start_audio(track)

    def toggle_radio(self) -> bool:
        self.radio_on = not self.radio_on
        if self.radio_on:
            self.suppressed_for_secret = False
        self.apply_state()
        return self.radio_on

    def toggle_sound_type(self) -> str:
        if self.sound_type == "Passive":
            self.sound_type = "Active"
            self.volume = self.ACTIVE_VOLUME
        else:
            self.sound_type = "Passive"
            self.volume = self.PASSIVE_VOLUME

        if self._pygame_mixer is not None:
            try:
                self._pygame_mixer.music.set_volume(self.volume)
            except Exception:
                pass

        if sys.platform == "win32" and self._winmm_ready:
            try:
                vol_mci = max(0, min(1000, int(round(self.volume * 1000))))
                ctypes.windll.winmm.mciSendStringW(
                    f"setaudio {self._winmm_alias} volume to {vol_mci}",
                    None,
                    0,
                    None,
                )
            except Exception:
                pass

        if (
            self.radio_on
            and not self.suppressed_for_secret
            and self._ffplay_proc is not None
            and self._pygame_mixer is None
        ):
            self.apply_state()

        return self.sound_type

    def set_secret_suppressed(self, suppressed: bool):
        self.suppressed_for_secret = suppressed
        self.apply_state()

    def shutdown(self):
        self.radio_on = False
        self.suppressed_for_secret = False
        self._stop_audio()


class GiftVideoOverlay(tk.Toplevel):
    """Оверлей для LOL.mp4 при запуске Gift Calculator, отцентрованный по середине."""

    def __init__(self, master, video_path: Path, on_done):
        super().__init__(master)
        self.on_done = on_done
        self._done_called = False
        self._cap = None
        self._ff_proc = None
        self._photo = None
        self._start_t = 0.0
        self._fps = 60.0
        self._frame_idx = 0
        self._last_size = (0, 0)
        self._cached_scale = 1.0

        self.title("Gift Animation")
        self.configure(bg=BG_BLACK)
        self.overrideredirect(True)

        w, h = 420, 520
        master.update_idletasks()
        self.update_idletasks()

        mw = master.winfo_width()
        mh = master.winfo_height()
        mx = master.winfo_rootx()
        my = master.winfo_rooty()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()

        if mw <= 10 or mh <= 10:
            x = max((sw - w) // 2, 0)
            y = max((sh - h) // 2, 0)
        else:
            x = mx + (mw - w) // 2
            y = my + (mh - h) // 2
            x = max(0, min(x, max(sw - w, 0)))
            y = max(0, min(y, max(sh - h, 0)))

        self.geometry(f"{w}x{h}+{x}+{y}")
        self.lift()
        self.attributes("-topmost", True)
        try:
            self.grab_set()
        except Exception:
            pass

        self.canvas = tk.Canvas(self, width=w, height=h, bg=BG_BLACK, highlightthickness=0, bd=0)
        self.canvas.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self._img_item = self.canvas.create_image(w // 2, h // 2, anchor="center")

        ffplay_exe = _find_ffplay()
        cap = _try_open_cv2_capture(video_path)
        if cap is None and cv2 is not None:
            reencoded = _reencode_for_cv2(video_path)
            if reencoded is not None:
                cap = _try_open_cv2_capture(reencoded)

        if cap is not None and cv2 is not None:
            self._cap = cap
            raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            self._fps = raw_fps if 10.0 <= raw_fps <= 144.0 else 60.0
            self._start_t = time.perf_counter()
            self._frame_idx = 0
            if ffplay_exe:
                try:
                    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                    self._ff_proc = subprocess.Popen(
                        [
                            ffplay_exe,
                            "-nodisp",
                            "-autoexit",
                            "-loglevel",
                            "quiet",
                            os.fspath(video_path),
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=flags,
                    )
                except Exception:
                    self._ff_proc = None
            self.after(9000, self.finish)
            self.after(1, self._next_frame)
            return

        if ffplay_exe:
            try:
                self._ff_proc = subprocess.Popen(
                    [
                        ffplay_exe,
                        "-noborder",
                        "-autoexit",
                        "-x",
                        str(w),
                        "-y",
                        str(h),
                        "-loglevel",
                        "quiet",
                        os.fspath(video_path),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                self._poll_ffplay()
                return
            except Exception:
                self._ff_proc = None

        self.canvas.create_text(
            w // 2,
            h // 2,
            text="cv2 не установлен",
            fill=GREEN_TEXT,
            font=("Arial", 22, "bold"),
        )
        self.after(1500, self.finish)

    def _poll_ffplay(self):
        if self._done_called:
            return
        if self._ff_proc is None or self._ff_proc.poll() is not None:
            self.finish()
            return
        self.after(80, self._poll_ffplay)

    def _next_frame(self):
        if self._done_called or self._cap is None or cv2 is None:
            return

        target_idx = int((time.perf_counter() - self._start_t) * self._fps)
        skips = 0
        while self._frame_idx < target_idx and skips < 10:
            if not self._cap.grab():
                self.finish()
                return
            self._frame_idx += 1
            skips += 1

        ok, frame = self._cap.read()
        if not ok or frame is None:
            self.finish()
            return
        self._frame_idx += 1

        t_draw = time.perf_counter()
        cw = max(self.canvas.winfo_width(), 1)
        ch = max(self.canvas.winfo_height(), 1)
        self._photo, self._last_size, self._cached_scale = _render_scaled_photo(
            frame, cw, ch, self._last_size, self._cached_scale
        )
        self.canvas.coords(self._img_item, cw // 2, ch // 2)
        self.canvas.itemconfigure(self._img_item, image=self._photo)

        draw_ms = (time.perf_counter() - t_draw) * 1000.0
        delay = max(1, int(round((1000.0 / max(self._fps, 1.0)) - draw_ms)))
        if not self._done_called:
            self.after(delay, self._next_frame)

    def finish(self):
        if self._done_called:
            return
        self._done_called = True
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
        if self._ff_proc is not None and self._ff_proc.poll() is None:
            try:
                self._ff_proc.terminate()
            except Exception:
                pass
            self._ff_proc = None
        try:
            self.grab_release()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass
        if callable(self.on_done):
            self.on_done()


class SteamAchievementToast(ctk.CTkFrame):
    """Отрисованная на Canvas ачивка в стиле Steam: Получили Secret wave."""

    def __init__(self, master, header_text: str, title_text: str, subtitle_text: str):
        super().__init__(
            master,
            width=360,
            height=84,
            fg_color="#171a21",
            border_width=2,
            border_color="#66c0f4",
            corner_radius=10,
        )
        self.pack_propagate(False)

        self.badge_canvas = ctk.CTkCanvas(
            self,
            width=64,
            height=64,
            bg="#1b2838",
            highlightthickness=1,
            highlightbackground="#66c0f4",
        )
        self.badge_canvas.pack(side="left", padx=(10, 10), pady=10)
        self._draw_badge()

        text_frame = ctk.CTkFrame(self, fg_color="transparent")
        text_frame.pack(side="left", fill="both", expand=True, padx=(0, 12), pady=10)

        ctk.CTkLabel(
            text_frame,
            text=header_text,
            font=("Segoe UI", 10, "bold"),
            text_color="#66c0f4",
            anchor="w",
        ).pack(fill="x")

        ctk.CTkLabel(
            text_frame,
            text=title_text,
            font=("Segoe UI", 14, "bold"),
            text_color="#ffffff",
            anchor="w",
        ).pack(fill="x", pady=(1, 0))

        ctk.CTkLabel(
            text_frame,
            text=subtitle_text,
            font=("Segoe UI", 11),
            text_color="#a4b0be",
            anchor="w",
        ).pack(fill="x")

    def _draw_badge(self):
        c = self.badge_canvas
        c.delete("all")
        c.create_oval(7, 7, 57, 57, fill="#23374d", outline="#66c0f4", width=2)
        c.create_oval(13, 13, 51, 51, fill="#121820", outline="#3d6c8a", width=1)
        c.create_polygon(23, 21, 41, 21, 38, 34, 26, 34, fill="#ffd166", outline="#f4a261", width=1)
        c.create_rectangle(29, 34, 35, 40, fill="#e9c46a", outline="")
        c.create_rectangle(24, 40, 40, 44, fill="#f4a261", outline="#ffd166", width=1)
        c.create_arc(18, 22, 26, 31, start=90, extent=180, style="arc", outline="#ffd166", width=2)
        c.create_arc(38, 22, 46, 31, start=270, extent=180, style="arc", outline="#ffd166", width=2)
        c.create_line(16, 49, 24, 46, 32, 50, 40, 46, 48, 49, fill="#66c0f4", width=2, smooth=True)


def _load_ico_via_win32(path: Path, size: int = 48) -> Image.Image | None:
    """Резервная загрузка .ico через Win32 ExtractIconExW + GetDIBits."""
    if sys.platform != "win32" or not path.exists():
        return None
    try:
        shell32 = ctypes.windll.shell32
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32

        large_hicon = (ctypes.c_void_p * 1)()
        small_hicon = (ctypes.c_void_p * 1)()
        count = shell32.ExtractIconExW(str(path), 0, large_hicon, small_hicon, 1)
        hicon = large_hicon[0] or small_hicon[0]
        if count <= 0 or not hicon:
            return None

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ("biSize", ctypes.c_uint32),
                ("biWidth", ctypes.c_int32),
                ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16),
                ("biBitCount", ctypes.c_uint16),
                ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32),
                ("biXPelsPerMeter", ctypes.c_int32),
                ("biYPelsPerMeter", ctypes.c_int32),
                ("biClrUsed", ctypes.c_uint32),
                ("biClrImportant", ctypes.c_uint32),
            ]

        hdc_screen = user32.GetDC(None)
        hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)

        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = size
        bmi.biHeight = -size
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0

        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(
            hdc_mem, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0
        )
        old_bmp = gdi32.SelectObject(hdc_mem, hbmp)

        gdi32.PatBlt(hdc_mem, 0, 0, size, size, 0x00000042)
        user32.DrawIconEx(hdc_mem, 0, 0, hicon, size, size, 0, None, 0x0003)

        buf_len = size * size * 4
        raw = ctypes.string_at(bits, buf_len)

        gdi32.SelectObject(hdc_mem, old_bmp)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(None, hdc_screen)
        user32.DestroyIcon(hicon)

        img = Image.frombuffer("RGBA", (size, size), raw, "raw", "BGRA", 0, 1)
        return img.copy()
    except Exception:
        return None


def load_pil_image(path: Path | None) -> Image.Image | None:
    if path is None or not path.exists():
        return None
    try:
        img = Image.open(path)
        if path.suffix.lower() == ".ico" and getattr(img, "ico", None):
            sizes = img.ico.sizes()
            if sizes:
                best = max(sizes, key=lambda s: s[0] * s[1])
                img.size = best
        rgba = img.convert("RGBA")
        if rgba.getbbox() is None and path.suffix.lower() == ".ico":
            win_img = _load_ico_via_win32(path, 48)
            if win_img is not None and win_img.getbbox() is not None:
                return win_img
        return rgba
    except Exception:
        if path.suffix.lower() == ".ico":
            return _load_ico_via_win32(path, 48)
        return None


def make_circular_avatar(pil_img: Image.Image, size: int = 38) -> Image.Image:
    """Обрезает изображение по кругу с антиалиасингом."""
    scale = 4
    big = size * scale
    resized = pil_img.convert("RGBA").resize((big, big), Image.Resampling.LANCZOS)

    mask = Image.new("L", (big, big), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((0, 0, big - 1, big - 1), fill=255)

    out = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    out.paste(resized, (0, 0), mask)
    return out.resize((size, size), Image.Resampling.LANCZOS)


class SuslerHubApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Susler Hub v1.0.0")
        self.geometry("1140x680")
        self.minsize(920, 560)
        self.configure(fg_color=BG_BLACK)

        self.running_procs: dict[int, dict] = {}
        self.card_status_labels: dict[str, tuple[str, ctk.CTkLabel]] = {}
        self.config_data: dict = self._load_config()
        self.apps: list[dict] = self._build_apps_list(self.config_data)
        self.radio = HubRadioController(BASE_DIR)
        self.sfx = SoundPlayer(BASE_DIR)

        self.secret_used_this_session: bool = False
        self.secret_active: bool = False
        self.secret_timer_id: str | None = None
        self._secret_cap = None
        self._secret_ff_proc: subprocess.Popen | None = None
        self._secret_frame_job: str | None = None
        self._secret_photo: ImageTk.PhotoImage | None = None
        self._secret_canvas_img_id: int | None = None
        self._secret_start_t: float = 0.0
        self._secret_fps: float = 60.0
        self._secret_frame_idx: int = 0
        self._secret_last_size: tuple[int, int, int, int] = (0, 0, 0, 0)
        self._secret_cached_scale: float = 1.0
        self._active_toast: SteamAchievementToast | None = None

        self.hub_icon_path: Path | None = self._find_hub_icon_path()
        self.hub_logo_img: ctk.CTkImage | None = self._load_hub_logo(size=(42, 42))
        self.creator_avatars: list[tuple[str, ctk.CTkImage | None]] = self._load_creator_avatars(
            size=38
        )

        self._bg_source_img: Image.Image | None = self._load_background_source()
        self._bg_photo: ImageTk.PhotoImage | None = None
        self._bg_canvas_item: int | None = None
        self._bg_resize_job: str | None = None
        self._last_bg_size: tuple[int, int] = (0, 0)

        if self.hub_icon_path and sys.platform == "win32":
            try:
                self.iconbitmap(str(self.hub_icon_path))
            except Exception:
                pass

        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(1, weight=1)

        self._init_achievements_dir()
        self._build_background()
        self._build_header()
        self._build_tools_panel()
        self._build_right_panel()
        self._build_secret_stage()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Configure>", self._schedule_bg_resize)
        self.after(20, self._animate_hub_open)
        self.after(100, self._render_background)
        self.after(700, self._poll_processes)

    def _build_secret_stage(self):
        """Встроенная в рабочую зону сцена проигрывания SECRET.mp4."""
        self.secret_stage = ctk.CTkFrame(
            self,
            fg_color=PANEL_BLACK,
            border_color=PURPLE_MAIN,
            border_width=2,
            corner_radius=12,
        )
        self.secret_canvas = tk.Canvas(
            self.secret_stage,
            bg=BG_BLACK,
            highlightthickness=0,
            bd=0,
        )
        self.secret_canvas.pack(fill="both", expand=True, padx=8, pady=8)
        self._secret_canvas_img_id = self.secret_canvas.create_image(0, 0, anchor="center")

    def _animate_hub_open(self):
        try:
            self.attributes("-alpha", 0.0)
        except Exception:
            return

        steps = 10

        def step(idx=0):
            try:
                alpha = min(1.0, (idx + 1) / steps)
                self.attributes("-alpha", alpha)
            except Exception:
                return
            if idx + 1 < steps:
                self.after(18, lambda: step(idx + 1))

        step(0)

    def _init_achievements_dir(self):
        ACHIEVEMENTS_DIR.mkdir(parents=True, exist_ok=True)
        if not ACHIEVEMENTS_FILE.exists():
            try:
                ACHIEVEMENTS_FILE.write_text("{}", encoding="utf-8")
            except Exception:
                pass

    def _unlock_achievement(self, ach_id: str, title: str, description: str) -> bool:
        self._init_achievements_dir()
        data: dict = {}
        try:
            data = json.loads(ACHIEVEMENTS_FILE.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = {}

        is_new = ach_id not in data
        if is_new:
            data[ach_id] = {
                "title": title,
                "description": description,
                "unlocked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            try:
                ACHIEVEMENTS_FILE.write_text(
                    json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            except Exception:
                pass
        return is_new

    def _show_steam_achievement(self, title: str, description: str, is_new: bool):
        if self._active_toast is not None and self._active_toast.winfo_exists():
            self._active_toast.destroy()

        header = "ДОСТИЖЕНИЕ РАЗБЛОКИРОВАНО (НОВОЕ)" if is_new else "ДОСТИЖЕНИЕ РАЗБЛОКИРОВАНО"
        toast = SteamAchievementToast(self, header, title, description)
        self._active_toast = toast

        toast.place(relx=0.98, rely=1.18, anchor="se")
        toast.lift()

        steps = 12
        target_rely = 0.90
        start_rely = 1.18
        delta = (target_rely - start_rely) / steps

        def animate_in(step_idx=0):
            if not toast.winfo_exists():
                return
            toast.place(relx=0.98, rely=start_rely + delta * step_idx, anchor="se")
            if step_idx < steps:
                self.after(16, lambda: animate_in(step_idx + 1))
            else:
                self.after(4500, animate_out)

        def animate_out(step_idx=0):
            if not toast.winfo_exists():
                return
            out_delta = (1.18 - target_rely) / steps
            toast.place(relx=0.98, rely=target_rely + out_delta * step_idx, anchor="se")
            if step_idx < steps:
                self.after(16, lambda: animate_out(step_idx + 1))
            else:
                toast.destroy()

        animate_in(0)

    def _on_team_name_click(self, event=None):
        """Срабатывает 1 раз за открытие программы: убирает рабочую зону и играет SECRET.mp4 внутри окна."""
        if self.secret_used_this_session or self.secret_active:
            return

        self.secret_used_this_session = True
        self.secret_active = True

        self.team_label.configure(
            text="By created SECRET",
            text_color=PURPLE_TEXT,
            cursor="arrow",
        )
        self.team_label.unbind("<Button-1>")

        secret_video = _find_secret_video()
        duration_ms = _get_video_duration_ms(secret_video)

        self.radio.set_secret_suppressed(True)
        self._sync_radio_ui()

        self.tools_container.grid_remove()
        self.right_panel.grid_remove()

        self.secret_stage.grid(
            row=1, column=0, columnspan=2, padx=16, pady=(0, 16), sticky="nsew"
        )
        self.update_idletasks()
        self._center_secret_image()

        is_new = self._unlock_achievement(
            ach_id="secret_wave",
            title="Получили Secret wave",
            description="Получили Secret wave",
        )
        self.sfx.play_sfx(_find_achievement_sound(), volume=max(0.55, self.radio.volume))
        self._show_steam_achievement(
            title="Получили Secret wave",
            description="Получили Secret wave",
            is_new=is_new,
        )

        self.secret_timer_id = self.after(duration_ms, self._disable_secret_mode)
        self._start_secret_playback(secret_video)

    def _center_secret_image(self):
        cw = max(self.secret_canvas.winfo_width(), 1)
        ch = max(self.secret_canvas.winfo_height(), 1)
        if self._secret_canvas_img_id is not None:
            self.secret_canvas.coords(self._secret_canvas_img_id, cw // 2, ch // 2)

    def _start_secret_playback(self, video_path: Path | None):
        self._stop_secret_playback()
        cw = max(self.secret_canvas.winfo_width(), 200)
        ch = max(self.secret_canvas.winfo_height(), 120)

        if not video_path or not video_path.exists():
            self.secret_canvas.create_text(
                cw // 2,
                ch // 2,
                text="SECRET.mp4 не найден",
                fill=PURPLE_TEXT,
                font=("Arial", 22, "bold"),
            )
            return

        ffplay_exe = _find_ffplay()
        if ffplay_exe:
            try:
                flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
                self._secret_ff_proc = subprocess.Popen(
                    [
                        ffplay_exe,
                        "-nodisp",
                        "-autoexit",
                        "-loglevel",
                        "quiet",
                        os.fspath(video_path),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=flags,
                )
            except Exception:
                self._secret_ff_proc = None

        cap = _try_open_cv2_capture(video_path)
        if cap is None and cv2 is not None:
            reencoded = _reencode_for_cv2(video_path)
            if reencoded is not None:
                cap = _try_open_cv2_capture(reencoded)

        if cap is not None and cv2 is not None:
            self._secret_cap = cap
            raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            self._secret_fps = raw_fps if 10.0 <= raw_fps <= 144.0 else 60.0
            self._secret_start_t = time.perf_counter()
            self._secret_frame_idx = 0
            self._secret_last_size = (0, 0, 0, 0)
            self._secret_cached_scale = 1.0
            self._next_secret_frame()
            return

        reason = "cv2 не установлен" if cv2 is None else f"cv2 не открыл: {video_path}"
        self.secret_canvas.create_text(
            cw // 2,
            ch // 2,
            text=reason,
            fill=PURPLE_TEXT,
            font=("Arial", 16, "bold"),
        )

    def _next_secret_frame(self):
        if not self.secret_active or self._secret_cap is None or cv2 is None:
            return

        target_idx = int((time.perf_counter() - self._secret_start_t) * self._secret_fps)
        skips = 0
        while self._secret_frame_idx < target_idx and skips < 10:
            if not self._secret_cap.grab():
                self._disable_secret_mode()
                return
            self._secret_frame_idx += 1
            skips += 1

        ok, frame = self._secret_cap.read()
        if not ok or frame is None:
            self._disable_secret_mode()
            return
        self._secret_frame_idx += 1

        t_draw = time.perf_counter()
        cw = max(self.secret_canvas.winfo_width(), 1)
        ch = max(self.secret_canvas.winfo_height(), 1)
        self._secret_photo, self._secret_last_size, self._secret_cached_scale = (
            _render_scaled_photo(
                frame, cw, ch, self._secret_last_size, self._secret_cached_scale
            )
        )
        if self._secret_canvas_img_id is not None:
            self.secret_canvas.coords(self._secret_canvas_img_id, cw // 2, ch // 2)
            self.secret_canvas.itemconfigure(
                self._secret_canvas_img_id, image=self._secret_photo
            )

        draw_ms = (time.perf_counter() - t_draw) * 1000.0
        delay = max(1, int(round((1000.0 / max(self._secret_fps, 1.0)) - draw_ms)))
        if self.secret_active:
            self._secret_frame_job = self.after(delay, self._next_secret_frame)

    def _stop_secret_playback(self):
        if self._secret_frame_job is not None:
            try:
                self.after_cancel(self._secret_frame_job)
            except Exception:
                pass
            self._secret_frame_job = None

        if self._secret_cap is not None:
            try:
                self._secret_cap.release()
            except Exception:
                pass
            self._secret_cap = None

        if self._secret_ff_proc is not None and self._secret_ff_proc.poll() is None:
            try:
                self._secret_ff_proc.terminate()
            except Exception:
                pass
            self._secret_ff_proc = None

        self._secret_photo = None
        self._secret_frame_idx = 0

    def _disable_secret_mode(self):
        if self.secret_timer_id is not None:
            try:
                self.after_cancel(self.secret_timer_id)
            except Exception:
                pass
            self.secret_timer_id = None

        self._stop_secret_playback()

        if not self.secret_active:
            return
        self.secret_active = False

        self.secret_stage.grid_remove()
        self.tools_container.grid()
        self.right_panel.grid()

        self.radio.set_secret_suppressed(False)
        self._sync_radio_ui()
        self.team_label.configure(
            text="By created 2Team2  ·  v1.0.0",
            text_color=GREEN_TEXT,
        )

    def _toggle_radio_button(self):
        self.radio.toggle_radio()
        self._sync_radio_ui()

    def _toggle_sound_type_button(self):
        self.radio.toggle_sound_type()
        self._sync_radio_ui()

    def _sync_radio_ui(self):
        if self.radio.suppressed_for_secret:
            self.radio_btn.configure(
                text="Radio: SECRET",
                fg_color=PURPLE_MAIN,
                hover_color=PURPLE_HOVER,
                text_color="#ffffff",
            )
            self.radio_track_lbl.configure(
                text=self.radio.current_label(),
                text_color=PURPLE_TEXT,
            )
        elif self.radio.radio_on:
            self.radio_btn.configure(
                text="Radio: ON",
                fg_color=GREEN_MAIN,
                hover_color=GREEN_HOVER,
                text_color="#07110a",
            )
            self.radio_track_lbl.configure(
                text=self.radio.current_label(),
                text_color=GREEN_TEXT,
            )
        else:
            self.radio_btn.configure(
                text="Radio: OFF",
                fg_color=CARD_BLACK,
                hover_color="#11161b",
                text_color="#9ca3af",
            )
            self.radio_track_lbl.configure(
                text="Radio OFF",
                text_color="#6b7280",
            )

        if self.radio.sound_type == "Active":
            self.sound_type_btn.configure(
                text="Sound type: Active",
                fg_color=AMBER_ACTIVE,
                hover_color=AMBER_HOVER,
                text_color="#07110a",
            )
        else:
            self.sound_type_btn.configure(
                text="Sound type: Passive",
                fg_color=CARD_BLACK,
                hover_color="#11161b",
                text_color=GREEN_TEXT,
            )

    def _on_close(self):
        if self.secret_timer_id is not None:
            try:
                self.after_cancel(self.secret_timer_id)
            except Exception:
                pass
        self._stop_secret_playback()
        self.radio.shutdown()
        self.destroy()

    def _resolve_path(self, raw_path: str) -> Path:
        found = resolve_asset(raw_path)
        if found:
            return found
        p = Path(raw_path)
        if not p.is_absolute():
            p = BASE_DIR / p
        return p.resolve()

    def _load_config(self) -> dict:
        cfg = resolve_asset("apps.json") or APPS_CONFIG_PATH
        if cfg.exists():
            try:
                data = json.loads(cfg.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception as exc:
                print(f"Ошибка чтения apps.json: {exc}")
        return {}

    def _build_apps_list(self, data: dict) -> list[dict]:
        loaded = list(data.get("apps", [])) if isinstance(data.get("apps"), list) else []

        if not loaded:
            loaded = [
                {
                    "id": "#01",
                    "name": "Gift Calculator",
                    "description": "Калькулятор подарков и живой фон",
                    "category": "Calculators",
                    "icon": "icon.ico",
                    "exe": "apps/GiftCalculator/GiftCalculator.exe",
                    "args": [],
                }
            ]

        next_num = len(loaded) + 1
        while len(loaded) < 3:
            loaded.append(
                {
                    "id": f"#{next_num:02d}",
                    "name": "coming soon....",
                    "description": "coming soon....",
                    "category": "General",
                    "coming_soon": True,
                }
            )
            next_num += 1

        return loaded

    def _load_creator_avatars(self, size: int = 38) -> list[tuple[str, ctk.CTkImage | None]]:
        result: list[tuple[str, ctk.CTkImage | None]] = []

        configured = self.config_data.get("creators")
        if isinstance(configured, list) and configured:
            for idx, item in enumerate(configured):
                if isinstance(item, str):
                    raw_path, label = item, f"Creator {idx + 1}"
                elif isinstance(item, dict):
                    raw_path = str(item.get("avatar") or item.get("icon") or "")
                    label = str(item.get("name") or f"Creator {idx + 1}")
                else:
                    continue

                ctk_img = None
                if raw_path:
                    pil_img = load_pil_image(self._resolve_path(raw_path))
                    if pil_img is not None:
                        circ = make_circular_avatar(pil_img, size=size)
                        ctk_img = ctk.CTkImage(light_image=circ, dark_image=circ, size=(size, size))
                result.append((label, ctk_img))
            return result

        name_pairs = [
            (
                "Susler",
                [
                    "creators/susler.png",
                    "creators/susler.jpg",
                    "creators/susler.webp",
                    "creators/creator1.png",
                    "creators/creator1.jpg",
                    "creators/avatar1.png",
                    "creators/avatar1.jpg",
                    "creator1.png",
                    "creator1.jpg",
                    "avatar1.png",
                    "avatar1.jpg",
                ],
            ),
            (
                "2Team2",
                [
                    "creators/creator2.png",
                    "creators/creator2.jpg",
                    "creators/creator2.webp",
                    "creators/2team2.png",
                    "creators/2team2.jpg",
                    "creators/avatar2.png",
                    "creators/avatar2.jpg",
                    "creator2.png",
                    "creator2.jpg",
                    "avatar2.png",
                    "avatar2.jpg",
                ],
            ),
        ]

        for label, candidates in name_pairs:
            ctk_img = None
            for cand in candidates:
                found = resolve_asset(cand)
                if found:
                    pil_img = load_pil_image(found)
                    if pil_img is not None:
                        circ = make_circular_avatar(pil_img, size=size)
                        ctk_img = ctk.CTkImage(
                            light_image=circ, dark_image=circ, size=(size, size)
                        )
                        break
            result.append((label, ctk_img))

        return result

    def _find_background_path(self) -> Path | None:
        for cand in (
            "voices of the void.jpg",
            "voices_of_the_void.jpg",
            "assets/voices of the void.jpg",
            "assets/voices_of_the_void.jpg",
        ):
            p = resolve_asset(cand)
            if p:
                return p
        return None

    def _load_background_source(self) -> Image.Image | None:
        bg_path = self._find_background_path()
        if not bg_path:
            return None
        img = load_pil_image(bg_path)
        if img is None:
            return None
        return ImageEnhance.Brightness(img.convert("RGB")).enhance(0.45)

    def _lower_bg_canvas(self):
        try:
            self.bg_canvas.tk.call("lower", self.bg_canvas._w)
        except Exception:
            pass

    def _build_background(self):
        self.bg_canvas = tk.Canvas(
            self,
            bg=BG_BLACK,
            highlightthickness=0,
            bd=0,
        )
        self.bg_canvas.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self._lower_bg_canvas()

    def _schedule_bg_resize(self, event=None):
        if event is not None and event.widget is not self:
            return
        if self._bg_resize_job is not None:
            self.after_cancel(self._bg_resize_job)
        self._bg_resize_job = self.after(80, self._render_background)

    def _render_background(self):
        self._bg_resize_job = None
        w = max(self.winfo_width(), 1)
        h = max(self.winfo_height(), 1)
        if w <= 2 or h <= 2:
            return

        self.bg_canvas.configure(width=w, height=h)
        self._lower_bg_canvas()

        if self.secret_active:
            self._center_secret_image()

        if self._bg_source_img is None:
            return

        if (w, h) != self._last_bg_size or self._bg_photo is None:
            self._last_bg_size = (w, h)
            src_w, src_h = self._bg_source_img.size
            scale = max(w / src_w, h / src_h)
            new_w = max(int(round(src_w * scale)), 1)
            new_h = max(int(round(src_h * scale)), 1)

            resized = self._bg_source_img.resize((new_w, new_h), Image.Resampling.BILINEAR)
            left = max((new_w - w) // 2, 0)
            top = max((new_h - h) // 2, 0)
            cropped = resized.crop((left, top, left + w, top + h))
            self._bg_photo = ImageTk.PhotoImage(cropped)

        if self._bg_canvas_item is None:
            self._bg_canvas_item = self.bg_canvas.create_image(
                0, 0, anchor="nw", image=self._bg_photo
            )
        else:
            self.bg_canvas.itemconfigure(self._bg_canvas_item, image=self._bg_photo)

    def _find_hub_icon_path(self) -> Path | None:
        for cand in ("hub_icon.ico", "assets/hub_icon.ico", "icon.ico"):
            p = resolve_asset(cand)
            if p:
                return p
        return None

    def _load_hub_logo(self, size: tuple[int, int] = (42, 42)) -> ctk.CTkImage | None:
        if not self.hub_icon_path:
            return None
        pil_img = load_pil_image(self.hub_icon_path)
        if pil_img is None:
            return None
        return ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=size)

    def _make_ctk_icon(self, icon_path_str: str, size: tuple[int, int]) -> ctk.CTkImage | None:
        if not icon_path_str:
            return None
        pil_img = load_pil_image(self._resolve_path(icon_path_str))
        if pil_img is None:
            return None
        return ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=size)

    def _find_app_icon(self, app_data: dict, size: tuple[int, int] = (32, 32)) -> ctk.CTkImage | None:
        if app_data.get("icon"):
            img = self._make_ctk_icon(app_data["icon"], size)
            if img is not None:
                return img

        for candidate in (
            "icon.ico",
            "app-icon.png",
            "assets/icon.ico",
            "assets/app-icon.png",
            "assets/gift.ico",
            "gift.ico",
            "apps/GiftCalculator/gift.ico",
            "apps/GiftCalculator/GiftCalculator.ico",
        ):
            img = self._make_ctk_icon(candidate, size)
            if img is not None:
                return img

        raw_exe = app_data.get("exe", "")
        if raw_exe:
            exe_path = self._resolve_path(raw_exe)
            for candidate in (
                exe_path.with_suffix(".ico"),
                exe_path.with_suffix(".png"),
                exe_path.parent / "icon.ico",
                exe_path.parent / "icon.png",
            ):
                img = self._make_ctk_icon(str(candidate), size)
                if img is not None:
                    return img
        return None

    def _build_header(self):
        header_frame = ctk.CTkFrame(
            self,
            fg_color=PANEL_BLACK,
            border_color=BORDER_DARK,
            border_width=1,
            corner_radius=12,
        )
        header_frame.grid(row=0, column=0, columnspan=2, padx=16, pady=(16, 10), sticky="ew")
        header_frame.grid_columnconfigure(1, weight=1)

        if self.hub_logo_img is not None:
            logo_box = ctk.CTkFrame(
                header_frame,
                width=46,
                height=46,
                corner_radius=10,
                fg_color=ROW_BLACK,
                border_color=BORDER_DARK,
                border_width=1,
            )
            logo_box.grid(row=0, column=0, padx=(14, 10), pady=10)
            logo_box.grid_propagate(False)

            logo_lbl = ctk.CTkLabel(logo_box, text="", image=self.hub_logo_img, fg_color="transparent")
            logo_lbl.place(relx=0.5, rely=0.5, anchor="center")
        else:
            badge = ctk.CTkLabel(
                header_frame,
                text="SH",
                width=42,
                height=42,
                corner_radius=10,
                fg_color=GREEN_MAIN,
                text_color="#07110a",
                font=ctk.CTkFont(size=15, weight="bold"),
            )
            badge.grid(row=0, column=0, padx=(14, 10), pady=10)

        title_box = ctk.CTkFrame(header_frame, fg_color="transparent")
        title_box.grid(row=0, column=1, pady=10, sticky="w")

        title_lbl = ctk.CTkLabel(
            title_box,
            text="Susler Hub",
            text_color="#f3f4f6",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        title_lbl.pack(anchor="w")

        self.team_label = ctk.CTkLabel(
            title_box,
            text="By created 2Team2  ·  v1.0.0",
            text_color=GREEN_TEXT,
            font=ctk.CTkFont(size=12, weight="bold"),
            cursor="hand2",
        )
        self.team_label.pack(anchor="w")
        self.team_label.bind("<Button-1>", self._on_team_name_click)

        radio_box = ctk.CTkFrame(
            header_frame,
            fg_color=ROW_BLACK,
            border_color=BORDER_DARK,
            border_width=1,
            corner_radius=10,
        )
        radio_box.grid(row=0, column=2, padx=(8, 8), pady=10, sticky="e")

        btns_row = ctk.CTkFrame(radio_box, fg_color="transparent")
        btns_row.pack(padx=8, pady=(6, 2))

        self.radio_btn = ctk.CTkButton(
            btns_row,
            text="Radio: OFF",
            width=112,
            height=28,
            corner_radius=8,
            fg_color=CARD_BLACK,
            hover_color="#11161b",
            border_color=BORDER_DARK,
            border_width=1,
            text_color="#9ca3af",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self._toggle_radio_button,
        )
        self.radio_btn.pack(side="left", padx=(0, 6))

        self.sound_type_btn = ctk.CTkButton(
            btns_row,
            text="Sound type: Passive",
            width=142,
            height=28,
            corner_radius=8,
            fg_color=CARD_BLACK,
            hover_color="#11161b",
            border_color=BORDER_DARK,
            border_width=1,
            text_color=GREEN_TEXT,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self._toggle_sound_type_button,
        )
        self.sound_type_btn.pack(side="left")

        self.radio_track_lbl = ctk.CTkLabel(
            radio_box,
            text="Radio OFF",
            text_color="#6b7280",
            font=ctk.CTkFont(family="Segoe UI", size=10),
        )
        self.radio_track_lbl.pack(padx=8, pady=(0, 6))

        creators_box = ctk.CTkFrame(
            header_frame,
            fg_color=ROW_BLACK,
            border_color=BORDER_DARK,
            border_width=1,
            corner_radius=10,
        )
        creators_box.grid(row=0, column=3, padx=(4, 14), pady=10, sticky="e")

        inner = ctk.CTkFrame(creators_box, fg_color="transparent")
        inner.pack(padx=10, pady=6)

        for label, avatar_img in self.creator_avatars:
            item = ctk.CTkFrame(inner, fg_color="transparent")
            item.pack(side="left", padx=5)

            if avatar_img is not None:
                av_lbl = ctk.CTkLabel(
                    item,
                    text="",
                    image=avatar_img,
                    width=38,
                    height=38,
                    fg_color="transparent",
                )
            else:
                initials = "".join(part[0].upper() for part in label.split()[:2]) or "2T"
                av_lbl = ctk.CTkLabel(
                    item,
                    text=initials,
                    width=38,
                    height=38,
                    corner_radius=19,
                    fg_color=CARD_BLACK,
                    text_color=GREEN_TEXT,
                    font=ctk.CTkFont(size=12, weight="bold"),
                )
            av_lbl.pack()

            name_tag = ctk.CTkLabel(
                item,
                text=label,
                text_color="#9ca3af",
                font=ctk.CTkFont(size=10),
            )
            name_tag.pack(pady=(2, 0))

    def _build_tools_panel(self):
        self.tools_container = ctk.CTkFrame(
            self,
            fg_color=PANEL_BLACK,
            border_color=BORDER_DARK,
            border_width=1,
            corner_radius=12,
        )
        self.tools_container.grid(row=1, column=0, padx=(16, 8), pady=(0, 16), sticky="nsew")
        self.tools_container.grid_columnconfigure(0, weight=1)
        self.tools_container.grid_rowconfigure(1, weight=1)

        top_lbl = ctk.CTkLabel(
            self.tools_container,
            text="Утилиты",
            text_color="#f3f4f6",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        top_lbl.grid(row=0, column=0, padx=16, pady=(14, 8), sticky="w")

        self.tabview = ctk.CTkTabview(
            self.tools_container,
            fg_color=PANEL_BLACK,
            segmented_button_fg_color=CARD_BLACK,
            segmented_button_selected_color=GREEN_MAIN,
            segmented_button_selected_hover_color=GREEN_HOVER,
            segmented_button_unselected_color=CARD_BLACK,
            segmented_button_unselected_hover_color="#11161b",
            text_color="#f3f4f6",
            text_color_disabled="#6b7280",
            border_color=BORDER_DARK,
            border_width=1,
            corner_radius=10,
        )
        self.tabview.grid(row=1, column=0, padx=14, pady=(0, 14), sticky="nsew")

        categories = ["All Tools"] + sorted({a.get("category", "General") for a in self.apps})
        for cat in categories:
            tab = self.tabview.add(cat)
            tab.grid_columnconfigure(0, weight=1)
            tab.grid_rowconfigure(0, weight=1)

            scroll = ctk.CTkScrollableFrame(tab, fg_color="transparent")
            scroll.grid(row=0, column=0, sticky="nsew")

            filtered = (
                self.apps
                if cat == "All Tools"
                else [a for a in self.apps if a.get("category", "General") == cat]
            )

            cols = 2
            for c in range(cols):
                scroll.grid_columnconfigure(c, weight=1)

            for idx, app_data in enumerate(filtered):
                r, c = idx // cols, idx % cols
                card = self._create_app_card(scroll, app_data, tab_name=cat, idx=idx)
                card.grid(row=r, column=c, padx=8, pady=8, sticky="nsew")

    def _create_app_card(self, parent, app_data: dict, tab_name: str, idx: int) -> ctk.CTkFrame:
        is_soon = (
            bool(app_data.get("coming_soon"))
            or app_data.get("name", "").strip().lower() == "coming soon...."
        )

        card = ctk.CTkFrame(
            parent,
            fg_color=SOON_CARD_BLACK if is_soon else CARD_BLACK,
            border_color=BORDER_DARK,
            border_width=1,
            corner_radius=12,
        )

        top_row = ctk.CTkFrame(card, fg_color="transparent")
        top_row.pack(fill="x", padx=12, pady=(12, 6))

        icon_box = ctk.CTkFrame(
            top_row,
            width=42,
            height=42,
            corner_radius=8,
            fg_color=ROW_BLACK,
            border_color=BORDER_DARK,
            border_width=1,
        )
        icon_box.pack(side="left")
        icon_box.pack_propagate(False)

        icon_img = None if is_soon else self._find_app_icon(app_data, size=(32, 32))
        if icon_img is not None:
            icon_lbl = ctk.CTkLabel(icon_box, text="", image=icon_img, fg_color="transparent")
        else:
            icon_lbl = ctk.CTkLabel(
                icon_box,
                text="•••" if is_soon else "ICO",
                text_color="#6b7280" if is_soon else GREEN_TEXT,
                font=ctk.CTkFont(size=11, weight="bold"),
                fg_color="transparent",
            )
        icon_lbl.place(relx=0.5, rely=0.5, anchor="center")

        id_lbl = ctk.CTkLabel(
            top_row,
            text=app_data.get("id", "#00"),
            fg_color=ROW_BLACK,
            text_color="#6b7280" if is_soon else GREEN_TEXT,
            corner_radius=6,
            padx=8,
            pady=2,
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        id_lbl.pack(side="right")

        name_lbl = ctk.CTkLabel(
            card,
            text="coming soon...." if is_soon else app_data.get("name", "Unnamed Tool"),
            text_color="#9ca3af" if is_soon else "#f3f4f6",
            font=ctk.CTkFont(size=15, weight="bold"),
            anchor="w",
        )
        name_lbl.pack(fill="x", padx=12, pady=(0, 4))

        desc_lbl = ctk.CTkLabel(
            card,
            text="coming soon...." if is_soon else app_data.get("description", ""),
            text_color="#6b7280" if is_soon else "#9ca3af",
            font=ctk.CTkFont(size=12),
            wraplength=240,
            justify="left",
            anchor="w",
        )
        desc_lbl.pack(fill="x", padx=12, pady=(0, 10))

        bottom_row = ctk.CTkFrame(card, fg_color="transparent")
        bottom_row.pack(fill="x", padx=12, pady=(0, 12))

        status_key = f"{tab_name}:{idx}:{app_data.get('id', '')}"
        status_lbl = ctk.CTkLabel(
            bottom_row,
            text="coming soon...." if is_soon else "Ready",
            text_color="#6b7280",
            font=ctk.CTkFont(size=11, weight="bold"),
        )
        status_lbl.pack(side="left")
        if not is_soon:
            self.card_status_labels[status_key] = (app_data.get("id", ""), status_lbl)

        launch_btn = ctk.CTkButton(
            bottom_row,
            text="coming soon...." if is_soon else "Запустить",
            width=112 if is_soon else 102,
            height=30,
            corner_radius=8,
            state="disabled" if is_soon else "normal",
            fg_color="#101418" if is_soon else GREEN_MAIN,
            hover_color="#101418" if is_soon else GREEN_HOVER,
            text_color="#6b7280" if is_soon else "#07110a",
            text_color_disabled="#6b7280",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=None if is_soon else (lambda item=app_data: self._launch_app(item)),
        )
        launch_btn.pack(side="right")

        return card

    def _build_right_panel(self):
        self.right_panel = ctk.CTkFrame(self, fg_color="transparent")
        self.right_panel.grid(row=1, column=1, padx=(8, 16), pady=(0, 16), sticky="nsew")
        self.right_panel.grid_columnconfigure(0, weight=1)
        self.right_panel.grid_rowconfigure(0, weight=1)
        self.right_panel.grid_rowconfigure(1, weight=1)

        active_frame = ctk.CTkFrame(
            self.right_panel,
            fg_color=PANEL_BLACK,
            border_color=BORDER_DARK,
            border_width=1,
            corner_radius=12,
        )
        active_frame.grid(row=0, column=0, pady=(0, 8), sticky="nsew")
        active_frame.grid_columnconfigure(0, weight=1)
        active_frame.grid_rowconfigure(1, weight=1)

        self.active_title = ctk.CTkLabel(
            active_frame,
            text="Active Tools (0)",
            text_color="#f3f4f6",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        self.active_title.grid(row=0, column=0, padx=14, pady=(12, 6), sticky="w")

        self.active_scroll = ctk.CTkScrollableFrame(active_frame, fg_color="transparent")
        self.active_scroll.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")
        self.active_scroll.grid_columnconfigure(0, weight=1)

        kill_frame = ctk.CTkFrame(
            self.right_panel,
            fg_color=PANEL_BLACK,
            border_color=BORDER_DARK,
            border_width=1,
            corner_radius=12,
        )
        kill_frame.grid(row=1, column=0, pady=(8, 0), sticky="nsew")
        kill_frame.grid_columnconfigure(0, weight=1)
        kill_frame.grid_rowconfigure(1, weight=1)

        kill_header = ctk.CTkFrame(kill_frame, fg_color="transparent")
        kill_header.grid(row=0, column=0, padx=14, pady=(12, 6), sticky="ew")
        kill_header.grid_columnconfigure(0, weight=1)

        kill_title = ctk.CTkLabel(
            kill_header,
            text="Kill Process",
            text_color="#f87171",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        kill_title.grid(row=0, column=0, sticky="w")

        kill_all_btn = ctk.CTkButton(
            kill_header,
            text="Kill All",
            width=78,
            height=28,
            corner_radius=8,
            fg_color=RED_KILL,
            hover_color=RED_KILL_HOVER,
            text_color="#ffffff",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._kill_all_processes,
        )
        kill_all_btn.grid(row=0, column=1, sticky="e")

        self.kill_scroll = ctk.CTkScrollableFrame(kill_frame, fg_color="transparent")
        self.kill_scroll.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")
        self.kill_scroll.grid_columnconfigure(0, weight=1)

    def _is_gift_calculator(self, app_data: dict, exe_path: Path) -> bool:
        haystack = " ".join(
            [
                str(app_data.get("id", "")),
                str(app_data.get("name", "")),
                str(app_data.get("category", "")),
                str(exe_path),
            ]
        ).lower()
        return (
            app_data.get("id") == "#01"
            or "gift" in haystack
            or "calculator" in haystack
            or "калькулятор" in haystack
        )

    def _launch_app(self, app_data: dict):
        raw_exe = app_data.get("exe", "")
        if not raw_exe:
            return

        exe_path = self._resolve_path(raw_exe)
        if not exe_path.exists():
            self._show_error(f"Файл не найден:\n{exe_path}\n\nПроверь путь в apps.json.")
            return

        gift_video = (
            _find_gift_video(app_data)
            if self._is_gift_calculator(app_data, exe_path)
            else None
        )
        if gift_video is not None:
            GiftVideoOverlay(self, gift_video, lambda: self._spawn_process(app_data, exe_path))
            return

        self._spawn_process(app_data, exe_path)

    def _spawn_process(self, app_data: dict, exe_path: Path):
        try:
            proc = subprocess.Popen(
                [str(exe_path), *app_data.get("args", [])],
                cwd=str(exe_path.parent),
            )
            self.running_procs[proc.pid] = {
                "proc": proc,
                "id": app_data.get("id", "#00"),
                "name": app_data.get("name", exe_path.name),
            }
            self._refresh_ui()
        except Exception as exc:
            self._show_error(f"Ошибка запуска:\n{exc}")

    def _show_error(self, message: str):
        win = ctk.CTkToplevel(self)
        win.title("Ошибка")
        win.geometry("420x170")
        win.resizable(False, False)
        win.configure(fg_color=PANEL_BLACK)
        win.grab_set()

        lbl = ctk.CTkLabel(
            win,
            text=message,
            wraplength=380,
            justify="left",
            text_color="#f3f4f6",
            font=ctk.CTkFont(size=12),
        )
        lbl.pack(padx=18, pady=(20, 12), fill="both", expand=True)

        btn = ctk.CTkButton(
            win,
            text="OK",
            width=96,
            fg_color=GREEN_MAIN,
            hover_color=GREEN_HOVER,
            text_color="#07110a",
            font=ctk.CTkFont(weight="bold"),
            command=win.destroy,
        )
        btn.pack(pady=(0, 16))

    def _kill_process(self, pid: int):
        entry = self.running_procs.get(pid)
        if not entry:
            return
        proc: subprocess.Popen = entry["proc"]
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                proc.kill()
        self.running_procs.pop(pid, None)
        self._refresh_ui()

    def _kill_all_processes(self):
        for pid in list(self.running_procs.keys()):
            self._kill_process(pid)

    def _poll_processes(self):
        dead_pids = [
            pid for pid, info in self.running_procs.items() if info["proc"].poll() is not None
        ]
        if dead_pids:
            for pid in dead_pids:
                self.running_procs.pop(pid, None)
        self._refresh_ui()
        self.after(700, self._poll_processes)

    def _refresh_ui(self):
        running_ids = {info.get("id") for info in self.running_procs.values()}

        for app_id, lbl in self.card_status_labels.values():
            if app_id in running_ids:
                lbl.configure(text="● Running", text_color=GREEN_TEXT)
            else:
                lbl.configure(text="Ready", text_color="#6b7280")

        self.active_title.configure(text=f"Active Tools ({len(self.running_procs)})")

        for child in self.active_scroll.winfo_children():
            child.destroy()
        for child in self.kill_scroll.winfo_children():
            child.destroy()

        for row_idx, (pid, info) in enumerate(self.running_procs.items()):
            active_row = ctk.CTkFrame(
                self.active_scroll,
                fg_color=ROW_BLACK,
                border_color=BORDER_DARK,
                border_width=1,
                corner_radius=8,
            )
            active_row.grid(row=row_idx, column=0, pady=3, sticky="ew")
            active_row.grid_columnconfigure(0, weight=1)

            txt = ctk.CTkLabel(
                active_row,
                text=f"●  {info['id']}  |  {info['name']}  |  PID: {pid}",
                text_color="#e5e7eb",
                font=ctk.CTkFont(size=12),
                anchor="w",
            )
            txt.grid(row=0, column=0, padx=10, pady=7, sticky="w")

            kill_row = ctk.CTkFrame(
                self.kill_scroll,
                fg_color=ROW_BLACK,
                border_color=BORDER_DARK,
                border_width=1,
                corner_radius=8,
            )
            kill_row.grid(row=row_idx, column=0, pady=3, sticky="ew")
            kill_row.grid_columnconfigure(0, weight=1)

            k_lbl = ctk.CTkLabel(
                kill_row,
                text=f"{info['id']}  {info['name']}  [PID {pid}]",
                text_color="#e5e7eb",
                font=ctk.CTkFont(size=12),
                anchor="w",
            )
            k_lbl.grid(row=0, column=0, padx=10, pady=6, sticky="w")

            k_btn = ctk.CTkButton(
                kill_row,
                text="Kill",
                width=64,
                height=26,
                corner_radius=6,
                fg_color=RED_KILL,
                hover_color=RED_KILL_HOVER,
                text_color="#ffffff",
                font=ctk.CTkFont(size=11, weight="bold"),
                command=lambda target_pid=pid: self._kill_process(target_pid),
            )
            k_btn.grid(row=0, column=1, padx=8, pady=6)


def main():
    _play_splash_screen()
    app = SuslerHubApp()
    app.mainloop()


if __name__ == "__main__":
    main()
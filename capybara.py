import os
import sys
import io
import random
from PIL import Image, ImageSequence
from PyQt5.QtWidgets import QApplication, QLabel, QWidget, QMenu, QAction
from PyQt5.QtCore import Qt, QTimer, QPoint, QByteArray, QBuffer
from PyQt5.QtGui import QMovie, QPixmap, QTransform


def get_gif_path(filename="capybara.gif"):
    desktop_path = os.path.join(os.path.expanduser("~"), "Desktop", filename)
    if os.path.exists(desktop_path):
        return desktop_path

    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled_path = os.path.join(sys._MEIPASS, filename)
        if os.path.exists(bundled_path):
            return bundled_path

    return os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)


def get_startup_script_path():
    startup_dir = os.path.join(
        os.environ.get("APPDATA", os.path.expanduser("~")),
        "Microsoft",
        "Windows",
        "Start Menu",
        "Programs",
        "Startup",
    )
    return os.path.join(startup_dir, "CapybaraPet.bat")


def is_autostart_enabled():
    return os.path.exists(get_startup_script_path())


def set_autostart(enabled):
    bat_path = get_startup_script_path()
    os.makedirs(os.path.dirname(bat_path), exist_ok=True)
    if enabled:
        if getattr(sys, "frozen", False):
            target = f'"{sys.executable}"'
        else:
            pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
            runner = pythonw if os.path.exists(pythonw) else sys.executable
            script_path = os.path.abspath(__file__)
            target = f'"{runner}" "{script_path}"'
        with open(bat_path, "w", encoding="utf-8") as f:
            f.write(f"@echo off\r\nstart \"\" {target}\r\n")
    else:
        if os.path.exists(bat_path):
            os.remove(bat_path)


def build_gif_bytes(gif_path, size=240, white_threshold=254):
    img = Image.open(gif_path)
    frames = []
    durations = []

    for frame in ImageSequence.Iterator(img):
        rgba = frame.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
        pixels = list(rgba.get_flattened_data())
        new_pixels = [
            (255, 255, 255, 0) if (r >= white_threshold and g >= white_threshold and b >= white_threshold) else (r, g, b, a)
            for r, g, b, a in pixels
        ]
        rgba.putdata(new_pixels)
        frames.append(rgba)
        durations.append(frame.info.get("duration", 80))

    pil_buf = io.BytesIO()
    frames[0].save(
        pil_buf,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        disposal=2,
    )

    out = QByteArray()
    out.append(pil_buf.getvalue())
    return out


class CapybaraPet(QWidget):
    def __init__(self, pet_size=240):
        super().__init__()
        self.pet_size = pet_size
        self.dragging = False
        self.offset = QPoint()
        self.is_walking = True
        self.direction = -1
        self.facing = -1
        self.gif_data = None
        self.initUI()

    def initUI(self):
        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)

        gif_file = get_gif_path("capybara.gif")
        self.gif_data = build_gif_bytes(gif_file, size=self.pet_size)

        self.buffer = QBuffer()
        self.buffer.setData(self.gif_data)
        self.buffer.open(QBuffer.ReadOnly)

        self.label = QLabel(self)
        self.movie = QMovie()
        self.movie.setDevice(self.buffer)
        self.movie.frameChanged.connect(self.render_current_frame)
        self.movie.start()

        self.resize(self.pet_size, self.pet_size)
        self.label.resize(self.pet_size, self.pet_size)

        screen = QApplication.primaryScreen().availableGeometry()
        self.screen_width = screen.width()
        self.screen_height = screen.height()
        self.move(self.screen_width // 2, screen.bottom() - self.pet_size)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_behavior)
        self.timer.start(50)

    def render_current_frame(self):
        img = self.movie.currentImage()
        if img.isNull():
            return
        pixmap = QPixmap.fromImage(img)
        if self.facing == 1:
            pixmap = pixmap.transformed(QTransform().scale(-1, 1))
        self.label.setPixmap(pixmap)

    def update_behavior(self):
        if self.dragging or not self.is_walking:
            return

        if random.randint(0, 100) < 2:
            self.direction = random.choice([-1, 0, 1])

        if self.direction in (-1, 1) and self.direction != self.facing:
            self.facing = self.direction
            self.render_current_frame()

        new_x = self.x() + (self.direction * 2)
        if new_x < 0:
            new_x = 0
            self.direction = 1
            self.facing = 1
            self.render_current_frame()
        elif new_x > self.screen_width - self.width():
            new_x = self.screen_width - self.width()
            self.direction = -1
            self.facing = -1
            self.render_current_frame()

        self.move(new_x, self.y())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.dragging = True
            self.offset = event.pos()
        elif event.button() == Qt.RightButton:
            self.show_context_menu(event.globalPos())

    def mouseMoveEvent(self, event):
        if self.dragging:
            self.move(self.mapToParent(event.pos() - self.offset))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.dragging = False

    def show_context_menu(self, pos):
        menu = QMenu(self)

        walk_action = QAction("Toggle Walk", self)
        walk_action.setCheckable(True)
        walk_action.setChecked(self.is_walking)
        walk_action.triggered.connect(self.toggle_walk)
        menu.addAction(walk_action)

        startup_action = QAction("Start with Windows", self)
        startup_action.setCheckable(True)
        startup_action.setChecked(is_autostart_enabled())
        startup_action.triggered.connect(self.toggle_autostart)
        menu.addAction(startup_action)

        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_action)

        menu.exec_(pos)

    def toggle_walk(self):
        self.is_walking = not self.is_walking

    def toggle_autostart(self, checked):
        set_autostart(checked)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    pet = CapybaraPet(pet_size=240)
    pet.show()
    sys.exit(app.exec_())

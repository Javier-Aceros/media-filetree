import sys
import os
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QHBoxLayout, QWidget, QPushButton, QLabel,
    QFileDialog, QHeaderView, QFrame, QSizePolicy
)
from PySide6.QtCore import Qt, QThread, Signal, QSize
from PySide6.QtGui import QColor, QFont, QBrush, QCursor, QFontDatabase

# ── File type sets ────────────────────────────────────────────────────────────
IMAGE_EXT = frozenset({
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".tif",
    ".webp", ".svg", ".ico", ".raw", ".heic", ".heif", ".avif",
    ".psd", ".xcf", ".cr2", ".nef", ".dng", ".arw", ".orf",
})
VIDEO_EXT = frozenset({
    ".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm",
    ".m4v", ".mpg", ".mpeg", ".3gp", ".ts", ".mts", ".vob",
    ".rmvb", ".rm", ".asf", ".divx", ".f4v",
})

# ── Catppuccin Mocha palette ──────────────────────────────────────────────────
BG       = "#1e1e2e"
BG2      = "#181825"
SURFACE  = "#313244"
OVERLAY  = "#45475a"
MUTED    = "#6c7086"
TEXT     = "#cdd6f4"
LAVENDER = "#b4befe"
BLUE     = "#89b4fa"
GREEN    = "#a6e3a1"
PEACH    = "#fab387"
PINK     = "#f38ba8"
MAUVE    = "#cba6f7"
YELLOW   = "#f9e2af"


# ── Directory scanner ─────────────────────────────────────────────────────────
def scan_dir(path: str) -> dict:
    """Recursively build a tree dict for *path*."""
    local_imgs = local_vids = 0
    local_bytes = 0
    children: list[dict] = []

    try:
        entries = sorted(os.scandir(path), key=lambda e: (e.is_file(), e.name.lower()))
    except PermissionError:
        entries = []

    for entry in entries:
        try:
            if entry.is_file(follow_symlinks=False):
                ext = Path(entry.name).suffix.lower()
                if ext in IMAGE_EXT:
                    local_imgs += 1
                    local_bytes += entry.stat().st_size
                elif ext in VIDEO_EXT:
                    local_vids += 1
                    local_bytes += entry.stat().st_size
            elif entry.is_dir(follow_symlinks=False):
                children.append(scan_dir(entry.path))
        except OSError:
            pass

    total_imgs  = local_imgs  + sum(c["total_imgs"]  for c in children)
    total_vids  = local_vids  + sum(c["total_vids"]  for c in children)
    total_bytes = local_bytes + sum(c["total_bytes"] for c in children)

    return {
        "name":        os.path.basename(path) or path,
        "path":        path,
        "local_imgs":  local_imgs,
        "local_vids":  local_vids,
        "local_bytes": local_bytes,
        "total_imgs":  total_imgs,
        "total_vids":  total_vids,
        "total_bytes": total_bytes,
        "total":       total_imgs + total_vids,
        "children":    children,
    }


def fmt_mb(n_bytes: int) -> str:
    """Format bytes as a human-readable string (MB / GB)."""
    mb = n_bytes / 1_048_576
    if mb >= 1024:
        return f"{mb / 1024:.2f} GB"
    if mb >= 0.1:
        return f"{mb:.1f} MB"
    if n_bytes > 0:
        return f"{n_bytes / 1024:.1f} KB"
    return "—"


# ── Background worker ─────────────────────────────────────────────────────────
class ScanWorker(QThread):
    finished = Signal(dict)

    def __init__(self, path: str):
        super().__init__()
        self.path = path

    def run(self):
        self.finished.emit(scan_dir(self.path))


# ── Main window ───────────────────────────────────────────────────────────────
class MediaTreeApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Media File Tree")
        self.resize(1050, 680)
        self._worker: ScanWorker | None = None
        self._build_ui()
        self._apply_styles()
        # Load the folder where the .exe / script lives by default
        if getattr(sys, "frozen", False):
            default_dir = os.path.dirname(sys.executable)
        else:
            default_dir = os.path.dirname(os.path.abspath(__file__))
        self._load_path(default_dir)

    # ── UI construction ───────────────────────────────────────────────────────
    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        vbox = QVBoxLayout(root)
        vbox.setContentsMargins(12, 12, 12, 12)
        vbox.setSpacing(8)

        # ── Toolbar ──────────────────────────────────────────────────────────
        toolbar = QFrame()
        toolbar.setObjectName("toolbar")
        tbox = QHBoxLayout(toolbar)
        tbox.setContentsMargins(12, 8, 12, 8)
        tbox.setSpacing(10)

        brand = QLabel("📂 Media File Tree")
        brand.setObjectName("brand")

        self.lbl_path = QLabel("Ninguna carpeta seleccionada")
        self.lbl_path.setObjectName("lblPath")
        self.lbl_path.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.lbl_path.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.btn_open = QPushButton("  Abrir carpeta")
        self.btn_open.setObjectName("btnPrimary")
        self.btn_open.setFixedHeight(34)
        self.btn_open.clicked.connect(self._pick_folder)

        self.btn_expand = QPushButton("Expandir todo")
        self.btn_expand.setObjectName("btnSecondary")
        self.btn_expand.setFixedHeight(34)
        self.btn_expand.clicked.connect(lambda: self.tree.expandAll())
        self.btn_expand.setEnabled(False)

        self.btn_collapse = QPushButton("Contraer todo")
        self.btn_collapse.setObjectName("btnSecondary")
        self.btn_collapse.setFixedHeight(34)
        self.btn_collapse.clicked.connect(lambda: self.tree.collapseAll())
        self.btn_collapse.setEnabled(False)

        tbox.addWidget(brand)
        tbox.addWidget(self.lbl_path)
        tbox.addWidget(self.btn_open)
        tbox.addWidget(self.btn_expand)
        tbox.addWidget(self.btn_collapse)
        vbox.addWidget(toolbar)

        # ── Legend ────────────────────────────────────────────────────────────
        legend = QFrame()
        legend.setObjectName("legend")
        lbox = QHBoxLayout(legend)
        lbox.setContentsMargins(14, 6, 14, 6)
        lbox.setSpacing(20)

        for color, text in [
            (BLUE,   "Carpeta"),
            (GREEN,  "🖼  Imágenes locales (sin hijos)"),
            (PEACH,  "🎬  Videos locales (sin hijos)"),
            (MAUVE,  "📊  Total (imágenes + videos incl. hijos)"),
            (YELLOW, "💾  Peso total (incl. hijos)"),
        ]:
            dot = QLabel("●")
            dot.setStyleSheet(f"color:{color}; font-size:15px;")
            lbl = QLabel(text)
            lbl.setObjectName("legendLabel")
            row = QFrame()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(5)
            rl.addWidget(dot)
            rl.addWidget(lbl)
            lbox.addWidget(row)

        lbox.addStretch()
        vbox.addWidget(legend)

        # ── Column headers ────────────────────────────────────────────────────
        col_headers = QFrame()
        col_headers.setObjectName("colHeaders")
        ch_box = QHBoxLayout(col_headers)
        ch_box.setContentsMargins(0, 0, 0, 0)
        ch_box.setSpacing(0)

        # ── Tree ──────────────────────────────────────────────────────────────
        self.tree = QTreeWidget()
        self.tree.setObjectName("fileTree")
        self.tree.setColumnCount(5)
        self.tree.setHeaderLabels([
            "Carpeta",
            "🖼 Imgs (local)",
            "🎬 Vids (local)",
            "📊 Total (con hijos)",
            "💾 Peso",
        ])
        hdr = self.tree.header()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        hdr.resizeSection(1, 130)
        hdr.resizeSection(2, 130)
        hdr.resizeSection(3, 160)
        hdr.resizeSection(4, 110)
        self.tree.setAlternatingRowColors(True)
        self.tree.setAnimated(True)
        self.tree.setIndentation(20)
        self.tree.setUniformRowHeights(True)
        vbox.addWidget(self.tree)

        # ── Status bar ────────────────────────────────────────────────────────
        self.lbl_status = QLabel("Listo  ·  Abre una carpeta para comenzar.")
        self.lbl_status.setObjectName("statusBar")
        self.lbl_status.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_status.setFixedHeight(26)
        vbox.addWidget(self.lbl_status)

    # ── Folder selection ──────────────────────────────────────────────────────
    def _pick_folder(self):
        path = QFileDialog.getExistingDirectory(
            self, "Seleccionar carpeta",
            self.lbl_path.text() if os.path.isdir(self.lbl_path.text()) else "",
        )
        if not path:
            return
        self._load_path(path)

    def _load_path(self, path: str):
        self.tree.clear()
        self.btn_expand.setEnabled(False)
        self.btn_collapse.setEnabled(False)
        self.lbl_path.setText(path)
        self.lbl_status.setText("⏳  Escaneando…")
        self.setCursor(QCursor(Qt.CursorShape.WaitCursor))

        self._worker = ScanWorker(path)
        self._worker.finished.connect(self._on_scan_done)
        self._worker.start()

    def _on_scan_done(self, data: dict):
        self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
        self._populate(data, None)
        self.tree.expandToDepth(0)
        self.btn_expand.setEnabled(True)
        self.btn_collapse.setEnabled(True)

        total_folders = self._count_nodes(self.tree.invisibleRootItem()) - 1
        self.lbl_status.setText(
            f"✅  Carpetas: {total_folders}  ·  "
            f"🖼 Imágenes totales: {data['total_imgs']}  ·  "
            f"🎬 Videos totales: {data['total_vids']}  ·  "
            f"📊 Archivos multimedia: {data['total']}  ·  "
            f"💾 Peso total: {fmt_mb(data['total_bytes'])}"
        )

    # ── Tree population ───────────────────────────────────────────────────────
    def _populate(self, data: dict, parent):
        item = QTreeWidgetItem(self.tree if parent is None else parent)

        # ── Column 0: folder name ─────────────────────────────────────────────
        item.setText(0, f"  📁  {data['name']}")
        item.setForeground(0, QBrush(QColor(BLUE)))
        f = QFont()
        f.setBold(True)
        item.setFont(0, f)
        item.setData(0, Qt.ItemDataRole.UserRole, data["path"])
        item.setToolTip(0, data["path"])

        # ── Column 1: local images ─────────────────────────────────────────────
        n = data["local_imgs"]
        item.setText(1, str(n) if n else "—")
        item.setTextAlignment(1, Qt.AlignmentFlag.AlignCenter)
        item.setForeground(1, QBrush(QColor(GREEN if n else MUTED)))
        if n:
            fb = QFont()
            fb.setBold(True)
            item.setFont(1, fb)

        # ── Column 2: local videos ─────────────────────────────────────────────
        n = data["local_vids"]
        item.setText(2, str(n) if n else "—")
        item.setTextAlignment(2, Qt.AlignmentFlag.AlignCenter)
        item.setForeground(2, QBrush(QColor(PEACH if n else MUTED)))
        if n:
            fb = QFont()
            fb.setBold(True)
            item.setFont(2, fb)

        # ── Column 3: total (imgs + vids incl. children) ──────────────────────
        total = data["total"]
        if total == 0:
            item.setText(3, "—")
            item.setForeground(3, QBrush(QColor(MUTED)))
        else:
            parts = []
            if data["total_imgs"]:
                parts.append(f"🖼 {data['total_imgs']}")
            if data["total_vids"]:
                parts.append(f"🎬 {data['total_vids']}")
            item.setText(3, "  ".join(parts))
            item.setForeground(3, QBrush(QColor(MAUVE)))
            fb = QFont()
            fb.setBold(True)
            item.setFont(3, fb)
        item.setTextAlignment(3, Qt.AlignmentFlag.AlignCenter)

        # ── Column 4: total size (incl. children) ─────────────────────────────
        b = data["total_bytes"]
        sz = fmt_mb(b)
        item.setText(4, sz)
        item.setTextAlignment(4, Qt.AlignmentFlag.AlignCenter)
        if b == 0:
            item.setForeground(4, QBrush(QColor(MUTED)))
        else:
            mb = b / 1_048_576
            if mb >= 1024:
                size_color = PINK      # GB → rojo/rosa llamativo
            elif mb >= 100:
                size_color = PEACH     # 100 MB+ → naranja
            elif mb >= 1:
                size_color = YELLOW    # 1–100 MB → amarillo
            else:
                size_color = GREEN     # KB → verde suave
            item.setForeground(4, QBrush(QColor(size_color)))
            fb = QFont()
            fb.setBold(True)
            item.setFont(4, fb)

        # ── Recurse ───────────────────────────────────────────────────────────
        for child in data["children"]:
            self._populate(child, item)

        return item

    def _count_nodes(self, item) -> int:
        count = item.childCount()
        for i in range(item.childCount()):
            count += self._count_nodes(item.child(i))
        return count

    # ── Styles ────────────────────────────────────────────────────────────────
    def _apply_styles(self):
        self.setStyleSheet(f"""
        * {{
            font-family: "Segoe UI", "Inter", Arial, sans-serif;
        }}
        QMainWindow, QWidget {{
            background-color: {BG};
            color: {TEXT};
            font-size: 13px;
        }}

        /* ── toolbar ── */
        #toolbar {{
            background-color: {BG2};
            border: 1px solid {SURFACE};
            border-radius: 10px;
        }}
        #brand {{
            font-size: 17px;
            font-weight: bold;
            color: {MAUVE};
            letter-spacing: 0.5px;
        }}
        #lblPath {{
            color: {MUTED};
            font-size: 11px;
        }}

        /* ── legend ── */
        #legend {{
            background-color: {BG2};
            border: 1px solid {SURFACE};
            border-radius: 8px;
        }}
        #legendLabel {{
            color: {MUTED};
            font-size: 12px;
        }}

        /* ── buttons ── */
        #btnPrimary {{
            background-color: {MAUVE};
            color: {BG};
            border: none;
            border-radius: 7px;
            padding: 0 16px;
            font-weight: bold;
            font-size: 13px;
        }}
        #btnPrimary:hover {{
            background-color: {LAVENDER};
        }}
        #btnPrimary:pressed {{
            background-color: {BLUE};
        }}
        #btnSecondary {{
            background-color: {SURFACE};
            color: {TEXT};
            border: none;
            border-radius: 7px;
            padding: 0 14px;
            font-size: 13px;
        }}
        #btnSecondary:hover {{
            background-color: {OVERLAY};
        }}
        #btnSecondary:disabled {{
            color: {MUTED};
        }}

        /* ── tree ── */
        #fileTree {{
            background-color: {BG2};
            alternate-background-color: {BG};
            border: 1px solid {SURFACE};
            border-radius: 10px;
            outline: none;
        }}
        #fileTree::item {{
            padding: 5px 2px;
            border-radius: 4px;
        }}
        #fileTree::item:hover {{
            background-color: {SURFACE};
        }}
        #fileTree::item:selected {{
            background-color: {OVERLAY};
            color: {TEXT};
        }}
        QHeaderView::section {{
            background-color: {SURFACE};
            color: {LAVENDER};
            padding: 7px 6px;
            border: none;
            border-right: 1px solid {BG};
            font-weight: bold;
            font-size: 12px;
        }}
        QHeaderView::section:first {{
            border-top-left-radius: 9px;
        }}
        QHeaderView::section:last {{
            border-right: none;
            border-top-right-radius: 9px;
        }}

        /* ── scrollbars ── */
        QScrollBar:vertical {{
            background: {BG2};
            width: 9px;
            border-radius: 4px;
            margin: 0;
        }}
        QScrollBar::handle:vertical {{
            background: {OVERLAY};
            border-radius: 4px;
            min-height: 24px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {MUTED};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QScrollBar:horizontal {{
            background: {BG2};
            height: 9px;
            border-radius: 4px;
        }}
        QScrollBar::handle:horizontal {{
            background: {OVERLAY};
            border-radius: 4px;
            min-width: 24px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: {MUTED};
        }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

        /* ── status bar ── */
        #statusBar {{
            background-color: {BG2};
            color: {MUTED};
            font-size: 12px;
            padding-left: 6px;
            border-top: 1px solid {SURFACE};
        }}
        """)


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MediaTreeApp()
    win.show()
    sys.exit(app.exec())

"""Cửa sổ hộp thoại Lưu thành... (Save As) và Mở tệp (Open) chuẩn Hệ điều hành cho Local & File System Access API cho Web Cloud."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

_CHILD_DIALOG_SCRIPT = r"""
import base64, json, sys, tkinter as tk
from tkinter import filedialog

cfg = json.loads(base64.b64decode(sys.argv[1]).decode("utf-8"))
root = tk.Tk()
root.withdraw()
try:
    root.attributes("-topmost", True)
except Exception:
    pass

mode = cfg.get("mode", "save")
init_dir = cfg.get("initial_dir") or ""
if mode == "save":
    path = filedialog.asksaveasfilename(
        title=cfg.get("title", "Lưu dự án Nhà phố BOQ"),
        initialdir=init_dir or None,
        initialfile=cfg.get("initial_file", "du_an_nha_pho.boq"),
        defaultextension=".boq",
        filetypes=[
            ("Dự án Nhà phố BOQ (*.boq)", "*.boq"),
            ("File JSON tương thích (*.json)", "*.json"),
            ("Tất cả tệp (*.*)", "*.*"),
        ],
    )
else:
    path = filedialog.askopenfilename(
        title=cfg.get("title", "Mở dự án Nhà phố BOQ"),
        initialdir=init_dir or None,
        filetypes=[
            ("Dự án Nhà phố (*.boq;*.json)", "*.boq *.json"),
            ("Dự án Nhà phố BOQ (*.boq)", "*.boq"),
            ("File JSON cũ (*.json)", "*.json"),
            ("Tất cả tệp (*.*)", "*.*"),
        ],
    )

try:
    root.destroy()
except Exception:
    pass

if path:
    sys.stdout.write(base64.b64encode(path.encode("utf-8")).decode("ascii"))
"""


def _run_tk_dialog(payload: dict) -> Optional[Path]:
    """Chạy hộp thoại Tkinter trong tiến trình con riêng để an toàn luồng với Streamlit & giữ chuẩn UTF-8 đường dẫn tiếng Việt."""
    b64_arg = base64.b64encode(json.dumps(payload, ensure_ascii=False).encode("utf-8")).decode("ascii")
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    try:
        proc = subprocess.run(
            [sys.executable, "-c", _CHILD_DIALOG_SCRIPT, b64_arg],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=300,
        )
    except Exception:
        return None
    out = (proc.stdout or "").strip()
    if proc.returncode != 0 or not out:
        return None
    try:
        decoded = base64.b64decode(out).decode("utf-8").strip()
        return Path(decoded) if decoded else None
    except Exception:
        return None


def pick_save_file_path(
    suggested_filename: str = "du_an_nha_pho.boq",
    initial_dir: str | Path | None = None,
    title: str = "Lưu dự án Nhà phố BOQ (Save As...)",
) -> Optional[Path]:
    """Mở cửa sổ Windows Explorer chọn thư mục & đặt tên file lưu (.boq) giống Excel/AutoCAD."""
    init_d = str(initial_dir) if initial_dir and Path(initial_dir).exists() else ""
    return _run_tk_dialog(
        {
            "mode": "save",
            "title": title,
            "initial_dir": init_d,
            "initial_file": suggested_filename or "du_an_nha_pho.boq",
        }
    )


def pick_open_file_path(
    initial_dir: str | Path | None = None,
    title: str = "Mở file dự án (.boq / .json)",
) -> Optional[Path]:
    """Mở cửa sổ Windows Explorer chọn file dự án (.boq hoặc .json) từ bất kỳ ổ đĩa/thư mục nào."""
    init_d = str(initial_dir) if initial_dir and Path(initial_dir).exists() else ""
    return _run_tk_dialog(
        {
            "mode": "open",
            "title": title,
            "initial_dir": init_d,
        }
    )


def build_web_save_as_button_html(
    data_bytes: bytes,
    suggested_filename: str,
    button_label: str = "📁 Lưu thành... (Chọn thư mục)",
) -> str:
    """Tạo nút HTML/JS dùng File System Access API (showSaveFilePicker) để mở hộp thoại Save As trên Chrome/Edge Cloud."""
    b64_data = base64.b64encode(data_bytes).decode("ascii")
    safe_fname = json.dumps(suggested_filename or "du_an_nha_pho.boq", ensure_ascii=False)
    safe_lbl = json.dumps(button_label, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><style>
  html, body {{ margin:0; padding:0; background:transparent; font-family: system-ui, -apple-system, sans-serif; }}
  #btn {{
    width: 100%; padding: 7px 10px; border-radius: 8px;
    border: 1px solid #34d399; background: #0f2e24; color: #ecfdf5;
    font-size: 13px; font-weight: 600; cursor: pointer;
    transition: background 0.15s ease, border-color 0.15s ease;
  }}
  #btn:hover {{ background: #14532d; border-color: #6ee7b7; }}
  #msg {{ font-size: 11px; color: #a7f3d0; margin-top: 4px; text-align: center; min-height: 14px; }}
</style></head>
<body>
  <button id="btn" type="button"></button>
  <div id="msg"></div>
  <script>
    const b64 = "{b64_data}";
    const fname = {safe_fname};
    const btn = document.getElementById("btn");
    const msg = document.getElementById("msg");
    btn.textContent = {safe_lbl};

    function b64ToUint8(str) {{
      const bin = atob(str);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      return bytes;
    }}

    btn.addEventListener("click", async () => {{
      const bytes = b64ToUint8(b64);
      const picker = (window.parent && typeof window.parent.showSaveFilePicker === "function")
        ? window.parent.showSaveFilePicker.bind(window.parent)
        : (typeof window.showSaveFilePicker === "function" ? window.showSaveFilePicker.bind(window) : null);

      if (picker) {{
        try {{
          const handle = await picker({{
            suggestedName: fname,
            types: [{{ description: "Dự án Nhà phố BOQ (*.boq)", accept: {{ "application/octet-stream": [".boq"] }} }}],
          }});
          const writable = await handle.createWritable();
          await writable.write(bytes);
          await writable.close();
          msg.textContent = "Đã lưu: " + handle.name;
          return;
        }} catch (err) {{
          if (err && err.name === "AbortError") {{
            msg.textContent = "Đã hủy chọn vị trí lưu.";
            return;
          }}
        }}
      }}
      // Fallback chuẩn cho Firefox / Safari / iframe hạn chế quyền
      const blob = new Blob([bytes], {{ type: "application/octet-stream" }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = fname;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      msg.textContent = "Đã tải xuống: " + fname;
    }});
  </script>
</body>
</html>"""

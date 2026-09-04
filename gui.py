# -*- coding: utf-8 -*-
"""GUI desktop (Tkinter) untuk Blankspot Detection - Kebun Sawit."""

import os
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import fiona

from .core import BlankspotConfig, run_pipeline, save_output

APP_TITLE = "Blankspot Detection - Kebun Sawit"
BRAND_NAME = "Fawaid Corp."


def _resource_path(relative_path):
    """Cari path asset baik saat dijalankan dari source maupun saat sudah
    dibundel jadi .exe oleh PyInstaller (yang mengekstrak ke folder temp)."""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_path, relative_path)


class LayerPicker(ttk.Frame):
    """Baris input: browse file (.shp) atau folder (.gdb) + dropdown layer untuk .gdb."""

    def __init__(self, parent, label):
        super().__init__(parent)
        self.path_var = tk.StringVar()
        self.layer_var = tk.StringVar()

        ttk.Label(self, text=label, width=14).grid(row=0, column=0, sticky="w")
        ttk.Entry(self, textvariable=self.path_var, width=45).grid(row=0, column=1, padx=4)
        ttk.Button(self, text="Browse .shp", command=self._browse_shp).grid(row=0, column=2, padx=2)
        ttk.Button(self, text="Browse .gdb", command=self._browse_gdb).grid(row=0, column=3, padx=2)

        self.layer_combo = ttk.Combobox(self, textvariable=self.layer_var, state="disabled", width=30)
        self.layer_combo.grid(row=1, column=1, sticky="w", padx=4, pady=(2, 6))

    def _browse_shp(self):
        path = filedialog.askopenfilename(
            title="Pilih Shapefile (.shp)",
            filetypes=[("Shapefile", "*.shp"), ("All files", "*.*")],
        )
        if not path:
            return
        self.path_var.set(path)
        self.layer_combo["values"] = []
        self.layer_combo["state"] = "disabled"
        self.layer_var.set("")

    def _browse_gdb(self):
        path = filedialog.askdirectory(title="Pilih folder File Geodatabase (.gdb)")
        if not path:
            return
        self.path_var.set(path)
        try:
            layers = fiona.listlayers(path)
        except Exception as exc:
            messagebox.showerror("Error", f"Gagal membaca layer .gdb:\n{exc}")
            return
        self.layer_combo["values"] = layers
        self.layer_combo["state"] = "readonly"
        if layers:
            self.layer_var.set(layers[0])

    def get(self):
        return self.path_var.get(), (self.layer_var.get() or None)


class BlankspotApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_TITLE}  |  {BRAND_NAME}")
        self.geometry("660x700")
        self.resizable(False, False)
        self._set_icon()
        self._build_ui()

    def _set_icon(self):
        try:
            icon_path = _resource_path(os.path.join("app", "assets", "icon.ico"))
            self.iconbitmap(icon_path)
        except Exception:
            pass  # kalau icon gagal dimuat, aplikasi tetap jalan normal

    def _build_ui(self):
        pad = {"padx": 10, "pady": 6}

        header = ttk.Frame(self)
        header.pack(fill="x", padx=10, pady=(8, 0))
        ttk.Label(
            header, text="Blankspot Detection", font=("Segoe UI", 14, "bold")
        ).pack(side="left")
        ttk.Label(
            header, text=BRAND_NAME, font=("Segoe UI", 10, "italic"), foreground="#40916C"
        ).pack(side="right")

        input_frame = ttk.LabelFrame(self, text="Input Data")
        input_frame.pack(fill="x", **pad)

        self.aoi_picker = LayerPicker(input_frame, "AOI Polygon")
        self.aoi_picker.pack(fill="x", padx=6, pady=4)
        self.point_picker = LayerPicker(input_frame, "Titik Sawit")
        self.point_picker.pack(fill="x", padx=6, pady=4)
        self.line_picker = LayerPicker(input_frame, "Jalan/Sungai")
        self.line_picker.pack(fill="x", padx=6, pady=4)

        param_frame = ttk.LabelFrame(self, text="Parameter (bisa disesuaikan)")
        param_frame.pack(fill="x", **pad)

        self.buffer_line_var = tk.DoubleVar(value=3.0)
        self.buffer_point_var = tk.DoubleVar(value=5.0)
        self.shrink_var = tk.DoubleVar(value=5.0)
        self.grow_var = tk.DoubleVar(value=4.8)
        self.smooth_var = tk.IntVar(value=2)
        self.min_area_var = tk.DoubleVar(value=50.0)

        self._param_row(param_frame, 0, "Buffer jalan/sungai (m)", self.buffer_line_var)
        self._param_row(param_frame, 1, "Buffer titik sawit (m)", self.buffer_point_var)
        self._param_row(param_frame, 2, "Shrink blankspot1 (m)", self.shrink_var)
        self._param_row(param_frame, 3, "Grow setelah shrink (m)", self.grow_var)
        self._param_row(param_frame, 4, "Iterasi smoothing", self.smooth_var)
        self._param_row(param_frame, 5, "Luas minimal (m2)", self.min_area_var)

        output_frame = ttk.LabelFrame(self, text="Output")
        output_frame.pack(fill="x", **pad)

        self.output_var = tk.StringVar()
        ttk.Label(output_frame, text="Simpan sebagai", width=14).grid(row=0, column=0, sticky="w")
        ttk.Entry(output_frame, textvariable=self.output_var, width=45).grid(row=0, column=1, padx=4)
        ttk.Button(output_frame, text="Browse...", command=self._browse_output).grid(row=0, column=2)

        self.run_btn = ttk.Button(self, text="Jalankan Deteksi Blankspot", command=self._run_clicked)
        self.run_btn.pack(pady=10)

        self.log_text = tk.Text(self, height=16, state="disabled", bg="#111", fg="#0f0")
        self.log_text.pack(fill="both", expand=True, padx=10, pady=(0, 4))

        footer = ttk.Frame(self)
        footer.pack(fill="x", padx=10, pady=(0, 8))
        ttk.Label(
            footer, text=f"© {BRAND_NAME}  —  Blankspot Detection Tool",
            font=("Segoe UI", 8), foreground="#888",
        ).pack(side="right")

    def _param_row(self, parent, row, label, var):
        ttk.Label(parent, text=label, width=24).grid(row=row, column=0, sticky="w", padx=6, pady=3)
        ttk.Entry(parent, textvariable=var, width=12).grid(row=row, column=1, sticky="w")

    def _browse_output(self):
        path = filedialog.asksaveasfilename(
            title="Simpan hasil sebagai",
            defaultextension=".gpkg",
            filetypes=[("GeoPackage", "*.gpkg"), ("Shapefile", "*.shp")],
        )
        if path:
            self.output_var.set(path)

    def _log(self, msg):
        self.log_text["state"] = "normal"
        self.log_text.insert("end", msg + "\n")
        self.log_text.see("end")
        self.log_text["state"] = "disabled"

    def _run_clicked(self):
        aoi_path, aoi_layer = self.aoi_picker.get()
        point_path, point_layer = self.point_picker.get()
        line_path, line_layer = self.line_picker.get()
        out_path = self.output_var.get()

        if not all([aoi_path, point_path, line_path, out_path]):
            messagebox.showwarning("Input belum lengkap", "Lengkapi semua input dan output terlebih dahulu.")
            return

        cfg = BlankspotConfig(
            buffer_line_m=self.buffer_line_var.get(),
            buffer_point_m=self.buffer_point_var.get(),
            shrink_m=self.shrink_var.get(),
            grow_m=self.grow_var.get(),
            smooth_iterations=self.smooth_var.get(),
            min_area_m2=self.min_area_var.get(),
        )

        self.run_btn["state"] = "disabled"
        self.log_text["state"] = "normal"
        self.log_text.delete("1.0", "end")
        self.log_text["state"] = "disabled"

        thread = threading.Thread(
            target=self._run_pipeline_thread,
            args=(aoi_path, aoi_layer, point_path, point_layer, line_path, line_layer, out_path, cfg),
            daemon=True,
        )
        thread.start()

    def _run_pipeline_thread(self, aoi_path, aoi_layer, point_path, point_layer, line_path, line_layer, out_path, cfg):
        try:
            result = run_pipeline(
                aoi_path, point_path, line_path, cfg,
                aoi_layer=aoi_layer, point_layer=point_layer, line_layer=line_layer,
                progress_cb=lambda msg: self.after(0, self._log, msg),
            )
            saved_path = save_output(result, out_path)
            self.after(0, self._log, f"Tersimpan di: {saved_path}")
            self.after(0, lambda: messagebox.showinfo("Selesai", f"Blankspot final tersimpan di:\n{saved_path}"))
        except Exception as exc:
            self.after(0, self._log, f"ERROR: {exc}")
            self.after(0, lambda: messagebox.showerror("Gagal", str(exc)))
        finally:
            self.after(0, lambda: self.run_btn.__setitem__("state", "normal"))


def main():
    app = BlankspotApp()
    app.mainloop()


if __name__ == "__main__":
    main()

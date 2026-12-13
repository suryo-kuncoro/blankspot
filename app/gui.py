# -*- coding: utf-8 -*-
"""GUI desktop (Tkinter) untuk Blankspot Detection - Plantation."""

import os
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from .core import BlankspotConfig, run_pipeline, save_output, BRAND_NAME

APP_TITLE = "Blankspot Detection - Plantation"


def _resource_path(relative_path):
    """Path asset, baik dari source maupun dari .exe PyInstaller (_MEIPASS)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, relative_path)


def list_gdb_layers(gdb_path):
    """Daftar feature class (nama, tipe geometri) di dalam File Geodatabase."""
    try:
        from pyogrio import list_layers
        rows = [(str(n), str(g) if g is not None else "") for n, g in list_layers(gdb_path)]
    except Exception:
        import fiona
        rows = [(n, "") for n in fiona.listlayers(gdb_path)]
    return [(n, g) for n, g in rows if g.lower() not in ("none", "")] or rows


class GdbLayerDialog(tk.Toplevel):
    """Dialog untuk memilih feature class di dalam .gdb."""

    def __init__(self, parent, gdb_path, layers, expected):
        super().__init__(parent)
        self.title("Pilih feature class di dalam .gdb")
        self.geometry("460x380")
        self.transient(parent)
        self.grab_set()
        self.result = None
        self._layers = layers
        self._expected = expected

        ttk.Label(self, text=os.path.basename(gdb_path), font=("Segoe UI", 10, "bold")).pack(
            anchor="w", padx=10, pady=(10, 0))
        ttk.Label(self, text="Double-click atau pilih lalu tekan OK", foreground="#666").pack(
            anchor="w", padx=10)

        self.show_all = tk.BooleanVar(value=False)
        ttk.Checkbutton(self, text="Tampilkan semua tipe geometri", variable=self.show_all,
                        command=self._fill).pack(anchor="w", padx=10, pady=(4, 0))

        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True, padx=10, pady=6)
        self.tree = ttk.Treeview(frame, columns=("name", "geom"), show="headings", height=10)
        self.tree.heading("name", text="Feature class")
        self.tree.heading("geom", text="Geometry")
        self.tree.column("name", width=280)
        self.tree.column("geom", width=120)
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self._ok())

        btns = ttk.Frame(self)
        btns.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(btns, text="OK", command=self._ok).pack(side="right")
        self._fill()
        self.wait_window(self)

    def _fill(self):
        self.tree.delete(*self.tree.get_children())
        rows = self._layers
        if not self.show_all.get() and self._expected:
            filtered = [r for r in rows if self._expected.lower() in r[1].lower()]
            rows = filtered or rows
        for name, geom in rows:
            self.tree.insert("", "end", values=(name, geom))
        kids = self.tree.get_children()
        if kids:
            self.tree.selection_set(kids[0])

    def _ok(self):
        sel = self.tree.selection()
        if sel:
            self.result = self.tree.item(sel[0], "values")[0]
            self.destroy()


class LayerPicker(ttk.Frame):
    """Input data: Shapefile (.shp) atau feature class di dalam File Geodatabase (.gdb)."""

    def __init__(self, parent, label, expected_geom, optional=False, on_change=None):
        super().__init__(parent)
        self.expected_geom = expected_geom
        self.on_change = on_change
        self.path = ""
        self.layer = None
        self.display_var = tk.StringVar()

        ttk.Label(self, text=label, width=26).grid(row=0, column=0, sticky="w")
        ttk.Entry(self, textvariable=self.display_var, width=44, state="readonly").grid(
            row=0, column=1, padx=4)
        ttk.Button(self, text=".shp", width=6, command=self._browse_shp).grid(row=0, column=2, padx=2)
        ttk.Button(self, text=".gdb", width=6, command=self._browse_gdb).grid(row=0, column=3, padx=2)
        if optional:
            ttk.Button(self, text="Clear", width=6, command=self.clear).grid(row=0, column=4, padx=2)

    def _set(self, path, layer=None):
        self.path, self.layer = path, layer
        self.display_var.set(f"{path}  ›  {layer}" if layer else path)
        if self.on_change:
            self.on_change()

    def clear(self):
        self._set("", None)

    def _browse_shp(self):
        path = filedialog.askopenfilename(
            title="Pilih Shapefile (.shp)",
            filetypes=[("Shapefile", "*.shp"), ("All files", "*.*")])
        if path:
            self._set(path, None)

    def _browse_gdb(self):
        gdb = filedialog.askdirectory(title="Pilih folder File Geodatabase (.gdb)")
        if not gdb:
            return
        if not gdb.lower().endswith(".gdb"):
            messagebox.showwarning("Bukan .gdb", "Folder yang dipilih bukan File Geodatabase (.gdb).")
            return
        try:
            layers = list_gdb_layers(gdb)
        except Exception as exc:
            messagebox.showerror("Error", f"Gagal membaca isi .gdb:\n{exc}")
            return
        if not layers:
            messagebox.showwarning("Kosong", "Tidak ada feature class di dalam .gdb ini.")
            return
        dlg = GdbLayerDialog(self.winfo_toplevel(), gdb, layers, self.expected_geom)
        if dlg.result:
            self._set(gdb, dlg.result)


class BlankspotApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_TITLE}  |  {BRAND_NAME}")
        self.geometry("720x800")
        self.minsize(720, 640)
        self._set_icon()
        self._build_ui()

    def _set_icon(self):
        try:
            self.iconbitmap(_resource_path(os.path.join("app", "assets", "icon.ico")))
        except Exception:
            pass

    def _build_ui(self):
        pad = {"padx": 10, "pady": 6}

        header = ttk.Frame(self)
        header.pack(fill="x", padx=10, pady=(8, 0))
        ttk.Label(header, text="Blankspot Detection", font=("Segoe UI", 14, "bold")).pack(side="left")
        ttk.Label(header, text=BRAND_NAME, font=("Segoe UI", 10, "italic"),
                  foreground="#40916C").pack(side="right")

        # ---- Input ----
        input_frame = ttk.LabelFrame(self, text="Input Data")
        input_frame.pack(fill="x", **pad)
        self.aoi_picker = LayerPicker(input_frame, "AOI Polygon", "Polygon")
        self.aoi_picker.pack(fill="x", padx=6, pady=4)
        self.point_picker = LayerPicker(input_frame, "Tree Point", "Point")
        self.point_picker.pack(fill="x", padx=6, pady=4)
        self.infra_picker = LayerPicker(input_frame, "Infrastructure buffer (Optional)", "Polygon",
                                        optional=True, on_change=self._toggle_infra)
        self.infra_picker.pack(fill="x", padx=6, pady=4)

        # ---- Parameter ----
        param_frame = ttk.LabelFrame(self, text="Adjust Parameter")
        param_frame.pack(fill="x", **pad)
        self.distance_var = tk.StringVar(value="10")
        self.infra_buf_var = tk.StringVar(value="3")
        self.min_area_var = tk.StringVar(value="50")

        self._param_row(param_frame, 0, "Distance Trees (m)", self.distance_var)
        self.infra_label, self.infra_entry = self._param_row(
            param_frame, 1, "Infrastructure buffer (Optional) (m)", self.infra_buf_var)
        self._param_row(param_frame, 2, "Minimum Area Detected (m²)", self.min_area_var)
        self._toggle_infra()

        # ---- Output ----
        output_frame = ttk.LabelFrame(self, text="Output")
        output_frame.pack(fill="x", **pad)
        self.output_var = tk.StringVar()
        ttk.Label(output_frame, text="Save As", width=26).grid(row=0, column=0, sticky="w", padx=6, pady=6)
        ttk.Entry(output_frame, textvariable=self.output_var, width=44).grid(row=0, column=1, padx=4)
        ttk.Button(output_frame, text="Browse...", command=self._browse_output).grid(row=0, column=2, padx=2)

        # ---- Run ----
        self.run_btn = ttk.Button(self, text="Running Program", command=self._run_clicked)
        self.run_btn.pack(pady=(10, 4))
        self.progress = ttk.Progressbar(self, mode="indeterminate", length=300)
        self.progress.pack(pady=(0, 6))

        # ---- Log ----
        log_frame = ttk.Frame(self)
        log_frame.pack(fill="both", expand=True, padx=10, pady=(0, 4))
        self.log_text = tk.Text(log_frame, height=14, state="disabled", bg="#111", fg="#0f0",
                                font=("Consolas", 9), wrap="word")
        sb = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=sb.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        footer = ttk.Frame(self)
        footer.pack(fill="x", padx=10, pady=(0, 8))
        ttk.Label(footer, text=f"© {BRAND_NAME}  —  Blankspot Detection Tool",
                  font=("Segoe UI", 8), foreground="#888").pack(side="right")

    def _param_row(self, parent, row, label, var):
        label_widget = ttk.Label(parent, text=label, width=34)
        label_widget.grid(row=row, column=0, sticky="w", padx=6, pady=3)
        entry = ttk.Entry(parent, textvariable=var, width=12)
        entry.grid(row=row, column=1, sticky="w")
        return label_widget, entry

    def _toggle_infra(self):
        """Isian Infrastructure buffer (m) muncul otomatis saat layer infrastruktur dipilih."""
        if self.infra_picker.path:
            self.infra_label.grid()
            self.infra_entry.grid()
        else:
            self.infra_label.grid_remove()
            self.infra_entry.grid_remove()

    def _browse_output(self):
        path = filedialog.asksaveasfilename(
            title="Save As", defaultextension=".gpkg",
            filetypes=[("GeoPackage", "*.gpkg"), ("Shapefile", "*.shp")])
        if path:
            self.output_var.set(path)

    def _log(self, msg):
        self.log_text["state"] = "normal"
        self.log_text.insert("end", msg + "\n")
        self.log_text.see("end")
        self.log_text["state"] = "disabled"

    @staticmethod
    def _num(text, name):
        try:
            return float(text.replace(",", "."))
        except ValueError:
            raise ValueError(f"Nilai '{name}' harus berupa angka.")

    def _run_clicked(self):
        if not self.aoi_picker.path or not self.point_picker.path or not self.output_var.get():
            messagebox.showwarning("Input belum lengkap",
                                   "Isi AOI Polygon, Tree Point, dan Save As terlebih dahulu.")
            return
        try:
            distance = self._num(self.distance_var.get(), "Distance Trees")
            min_area = self._num(self.min_area_var.get(), "Minimum Area Detected")
            infra_buf = 0.0
            if self.infra_picker.path:
                infra_buf = self._num(self.infra_buf_var.get(), "Infrastructure buffer")
            if distance <= 0 or min_area < 0 or infra_buf < 0:
                raise ValueError("Parameter tidak boleh bernilai negatif/nol.")
        except ValueError as exc:
            messagebox.showwarning("Parameter tidak valid", str(exc))
            return

        cfg = BlankspotConfig(distance_trees_m=distance, infra_buffer_m=infra_buf, min_area_m2=min_area)

        self.run_btn["state"] = "disabled"
        self.progress.start(12)
        self.log_text["state"] = "normal"
        self.log_text.delete("1.0", "end")
        self.log_text["state"] = "disabled"
        self._log(f"Program dimulai — {BRAND_NAME}")

        out_path = self.output_var.get()
        args = (cfg, out_path)
        threading.Thread(target=self._worker, args=args, daemon=True).start()

    def _worker(self, cfg, out_path):
        try:
            result = run_pipeline(
                self.aoi_picker.path, self.point_picker.path, cfg,
                infra_path=self.infra_picker.path or None,
                aoi_layer=self.aoi_picker.layer, point_layer=self.point_picker.layer,
                infra_layer=self.infra_picker.layer,
                progress_cb=lambda m: self.after(0, self._log, m),
            )
            if result.empty:
                self.after(0, lambda: messagebox.showinfo(
                    "Selesai", "Tidak ada blankspot yang terdeteksi dengan parameter ini."))
                return
            self.after(0, self._log, "Menyimpan hasil ...")
            saved = save_output(result, out_path)
            self.after(0, self._log, f"Tersimpan di: {saved}")
            self.after(0, lambda: messagebox.showinfo("Selesai", f"Hasil tersimpan di:\n{saved}"))
        except Exception as exc:
            self.after(0, self._log, f"ERROR: {exc}")
            self.after(0, lambda e=exc: messagebox.showerror("Gagal", str(e)))
        finally:
            self.after(0, self.progress.stop)
            self.after(0, lambda: self.run_btn.configure(state="normal"))


def main():
    BlankspotApp().mainloop()


if __name__ == "__main__":
    main()

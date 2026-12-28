"""Frequency explorer for the last validated offline firmware snapshot."""
import tkinter as tk
from tkinter import ttk

from filter_map import (PATHS, SCHEMATIC, attenuation, inspect_frequency, mapped,
                        path_label, report_for)
from platform_ui import ui_font
from firmware_core import BANDS


def numbers(values):
    return " / ".join(map(str, values)) or "—"


def mhz(khz):
    return f"{khz/1000:.3f}"


def make_table(book, title, headings, widths):
    frame = ttk.Frame(book)
    book.add(frame, text=title)
    tree = ttk.Treeview(frame, columns=headings, show="headings", height=7, selectmode="browse")
    for key, width in zip(headings, widths):
        tree.column(key, anchor="center", width=width, minwidth=45)
        tree.heading(key, text=key)
    bar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    tree.pack(fill="both", expand=True)
    return tree


class FilterView(tk.Toplevel):
    def __init__(self, parent, image, initial):
        super().__init__(parent)
        self.title("AmpSuite  •  Output filter map")
        self.transient(parent.winfo_toplevel())
        self.configure(bg="#0F0F1A")
        self.geometry(f"{min(900,self.winfo_screenwidth()-40)}x{min(670,self.winfo_screenheight()-70)}")
        self.minsize(720, 490)
        self.bind("<Escape>", lambda event: self.destroy())
        self.image = image
        self.supported = image is None or mapped(image)
        self.reading = None
        body = ttk.Frame(self, padding=14)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(4, weight=1)
        top = ttk.Frame(body)
        top.grid(row=0, column=0, sticky="ew")
        ttk.Label(top, text="Output filter map", style="Guide.TLabel").pack(side="left")
        ttk.Button(top, text="Close", command=self.destroy).pack(side="right")
        self.khz = tk.StringVar(self, value=initial)
        ttk.Label(top, text="kHz").pack(side="right", padx=(4, 16))
        self.entry = ttk.Entry(top, textvariable=self.khz, width=9)
        self.entry.pack(side="right")
        ttk.Label(top, text="Frequency").pack(side="right", padx=8)
        name = f"{image.filename}   •   Last validated values" if image else "Reference only   •   No package loaded"
        ttk.Label(body, text=name, style="Small.TLabel", width=1).grid(row=1, column=0, sticky="ew", pady=4)
        self.status = ttk.Label(body, style="Banner.TLabel", anchor="w", width=1)
        self.status.grid(row=2, column=0, sticky="ew", pady=3)
        self.detail = ttk.Label(body, width=1)
        self.detail.grid(row=3, column=0, sticky="ew", pady=4)
        self.book = ttk.Notebook(body)
        self.book.grid(row=4, column=0, sticky="nsew", pady=4)
        self.paths = None
        if self.supported:
            self.paths = make_table(self.book, "2K-FA paths",
                                    ("ID", "Inclusive MHz", "Bands", "Relay pair", "H2 MHz", "H3 MHz"),
                                    (46, 155, 130, 100, 145, 145))
            for fid, spec in PATHS.items():
                ranges = [f"{mhz(spec.low*k)}–{mhz(spec.high*k)}" for k in (1,2,3)]
                self.paths.insert("", "end", iid=str(fid), values=(
                    fid, ranges[0], spec.bands, path_label(fid), *ranges[1:]))
            self.link_table(self.paths, lambda iid: PATHS[int(iid)].low)
        if image:
            report = report_for(image)
            bands = make_table(self.book, "Operating rows",
                               ("Band", "Stored ID", "Relay pair", "Slot", "Low kHz", "High kHz"),
                               (110, 110, 115, 80, 105, 105))
            ordered = sorted(image.sub, key=lambda r: r.low)
            for n, r in enumerate(ordered):
                bands.insert("", "end", iid=str(n), values=(BANDS[r.band], r.filter,
                             path_label(r.filter) if self.supported else "Unverified", r.slot, r.low, r.high))
            self.link_table(bands, lambda iid: ordered[int(iid)].low)
            if self.supported:
                exceptions = report["exceptions"]
                self.differences = make_table(self.book, f"Check ranges ({len(exceptions)})",
                                             ("Low kHz", "High kHz", "Stored ID", "Drawing ID", "Reason"),
                                             (100, 100, 105, 115, 210))
                for n, item in enumerate(exceptions):
                    ref = item["reference_id"]
                    self.differences.insert("", "end", iid=str(n), values=(
                        item["low_khz"], item["high_khz"], item["stored_id"],
                        ref if ref is not None else "—",
                        "Different filter" if ref is not None else "Outside drawing"))
                self.link_table(self.differences, lambda iid: exceptions[int(iid)]["low_khz"])
        self.plot = tk.Canvas(self.book, bg="#122333", highlightthickness=0, height=150)
        if self.supported:
            self.book.add(self.plot, text="Response curve")
            self.plot.bind("<Configure>", lambda event: self.draw())
        self.harmonics = ttk.Frame(body, style="Face.TFrame", padding=6)
        self.harmonics.grid(row=5, column=0, sticky="ew", pady=4)
        self.cards = []
        for k in range(4):
            self.harmonics.columnconfigure(k, weight=1, uniform="hf")
            label = ttk.Label(self.harmonics, style="Meter.TLabel", justify="center", anchor="center")
            label.grid(row=0, column=k, sticky="ew")
            self.cards.append(label)
        note = (f"{SCHEMATIC}. Shared boundaries use the higher path.\n"
                "Ideal 50 Ω model. Extra rejection is relative to the carrier. Output dBc and relay state are unverified."
                if self.supported else "No verified physical map for this model. Only stored IDs and harmonic frequencies are shown.")
        ttk.Label(body, text=note, style="Small.TLabel", justify="left", wraplength=680).grid(
            row=6, column=0, sticky="w", pady=3)
        ttk.Label(body, text="Double-click a row or press Enter to inspect its lower edge. Esc closes this window.",
                  style="Small.TLabel").grid(row=7, column=0, sticky="w")
        self.khz.trace_add("write", self.refresh)
        self.refresh()
        self.entry.focus_set()
        self.entry.selection_range(0, "end")

    def link_table(self, tree, frequency):
        def jump(event):
            item = tree.focus()
            if item:
                self.khz.set(str(frequency(item)))
        tree.bind("<Double-1>", jump)
        tree.bind("<Return>", jump)

    def refresh(self, *_):
        value = self.khz.get().strip()
        if self.paths is not None:
            self.paths.selection_set(())
        self.reading = None
        if not (value.isascii() and value.isdigit() and len(value) <= 5 and int(value)):
            self.status.configure(text="Enter a positive frequency in whole kHz, up to 99999.")
            self.detail.configure(text="")
            for label in self.cards:
                label.configure(text="—\n—")
            self.draw()
            return
        r = self.reading = inspect_frequency(self.image, int(value))
        model, ref = r["model_id"], r["reference_id"]
        if model is not None:
            self.paths.selection_set(str(model))
            self.paths.see(str(model))
        if not self.supported:
            status = "Physical path unverified for this family"
        elif r["mismatch"]:
            status = f"Check crossover   •   Stored ID {numbers(r['stored_ids'])}   /   Drawing ID {ref}"
        elif r["basis"] == "schematic only":
            status = f"Drawing ID {ref} only   •   No operating row at this frequency"
        elif model is None:
            status = "No unique mapped path at this frequency"
        elif ref is None:
            status = f"Stored ID {model}   •   Frequency outside the drawing ranges"
        else:
            status = f"Stored ID {model} matches drawing   •   {PATHS[model].bands}"
        if model is not None:
            status += "   •   " + path_label(model)
        self.status.configure(text=status, foreground="#FFB84D" if r["mismatch"] or ref is None
                              or not r["stored_ids"] else "#65E0D1")
        self.detail.configure(text=f"{mhz(r['khz'])} MHz    •    CAT {numbers(r['cat_ids'])}    •    "
                              f"ATU slot {numbers(r['slots'])}    •    Stored filter {numbers(r['stored_ids'])}")
        for label, h in zip(self.cards, r["harmonics"]):
            extra = h["extra_db"]
            detail = "No model" if extra is None else f"{extra:.1f} dB extra"
            label.configure(text=f"H{h['order']}   {mhz(h['khz'])} MHz\n{detail}")
        self.draw()

    def draw(self):
        graph = self.plot
        graph.delete("all")
        if not self.reading or self.reading["model_id"] is None:
            graph.create_text(15, 15, text="No response model for this selection.", anchor="nw", fill="#C8D8E8")
            return
        width, height = graph.winfo_width(), graph.winfo_height()
        if width < 200 or height < 95:
            return
        fid, freq = self.reading["model_id"], self.reading["khz"]
        def point(khz):
            return (48+(width-68)*khz/(5.25*freq), 30+(height-60)*min(80,attenuation(fid, khz))/80)
        for db in (0,20,40,60,80):
            y = 30+(height-60)*db/80
            graph.create_line(44,y,width-10,y,fill="#294559")
            graph.create_text(38,y,text=str(db),anchor="e",fill="#AAC4D4")
        graph.create_text(12,10,text="dB loss",anchor="w",fill="#AAC4D4")
        graph.create_line(*[point(5.25*freq*n/600) for n in range(601)],fill="#00B4D8",width=2)
        for k in range(1,6):
            x,y = point(freq*k)
            graph.create_line(x,26,x,height-27,fill="#788C9B",dash=(3,4))
            graph.create_oval(x-4,y-4,x+4,y+4,fill="#FFB84D",outline="")
            graph.create_text(x,13,text="Carrier" if k==1 else f"H{k}",fill="#DDEAF5",font=ui_font(9))
            graph.create_text(x,height-13,text=mhz(freq*k),fill="#DDEAF5",font=ui_font(9))
        graph.create_text(10,height-13,text="MHz",anchor="w",fill="#AAC4D4")

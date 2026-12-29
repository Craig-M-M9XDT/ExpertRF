"""Frequency explorer for the last validated offline firmware snapshot."""
import tkinter as tk
from tkinter import ttk

from filter_map import (PATHS, SCHEMATIC, attenuation, inspect_frequency, mapped,
                        path_label, report_for)
from platform_ui import ui_font
from firmware_core import BANDS, PROFILES
from filter_controls import MODELS, board_reference, selector_table, word_for, path_note, profile_basis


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
        self.table = selector_table(image)
        self.selectors = None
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
            circuit = make_table(self.book, "Board wiring",
                                 ("ID", "Connector", "Line", "Driver", "Output", "Relays", "Inductors"),
                                 (40, 100, 75, 80, 90, 100, 150))
            for fid in PATHS:
                part = board_reference(fid)
                circuit.insert("", "end", iid=str(fid), values=(
                    fid, part["connector"], part["input"], part["driver"], part["output"],
                    path_label(fid), "  ".join(part["coils"])))
            self.link_table(circuit, lambda iid: PATHS[int(iid)].low)
        if not image:
            profiles = make_table(self.book, "Version index",
                                  ("Model", "File", "Release", "Rows", "Evidence to check"),
                                  (125, 55, 165, 55, 260))
            profiles.insert("", "end", values=("1K-FA II", "—", "SCE-PE000060 M2", "—", "Variable ATU network, no PK map"))
            for p in sorted(PROFILES, key=lambda p: (p.extension, p.release)):
                profiles.insert("", "end", values=(MODELS[p.extension], p.extension[1:].upper(),
                                p.release, p.active_rows, profile_basis(p)))
            self.index_tab = profiles.master
            self.book.bind("<<NotebookTabChanged>>", self.refresh)
        if image:
            report = report_for(image)
            if self.table:
                self.selectors = make_table(self.book, "Selector map",
                    ("Band", "Stored ID", "Word", "Low kHz", "High kHz", "Control pattern"),
                    (100, 85, 85, 90, 95, 175))
                self.groups = []
                for r in sorted(image.sub, key=lambda row: row.low):
                    if (self.groups and self.groups[-1][:2] == [r.band, r.filter]
                            and r.low <= self.groups[-1][3]+1):
                        self.groups[-1][3] = max(self.groups[-1][3], r.high)
                    else:
                        self.groups.append([r.band, r.filter, r.low, r.high])
                for n, (band, fid, lo, hi) in enumerate(self.groups):
                    self.selectors.insert("", "end", iid=str(n), values=(
                        BANDS[band], fid, word_for(self.table, fid) or "—", lo, hi, path_note(fid)))
                self.link_table(self.selectors, lambda iid: self.groups[int(iid)][2])
            bands = make_table(self.book, "Operating rows",
                               ("Band", "Stored ID", "Word" if self.table else "Relay pair", "Slot", "Low kHz", "High kHz"),
                               (110, 110, 115, 80, 105, 105))
            ordered = sorted(image.sub, key=lambda r: r.low)
            for n, r in enumerate(ordered):
                bands.insert("", "end", iid=str(n), values=(BANDS[r.band], r.filter,
                             path_label(r.filter) if self.supported else (word_for(self.table, r.filter) or "Unverified"), r.slot, r.low, r.high))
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
        if self.table:
            info = report["selector"]
            note = (f"{report['package_family']} by extension   •   Bank 2 {info['payload_offset_hex']}   •   "
                    f"{info['evidence']}\nSelector bits do not identify relay numbers, RF cutoffs or TX permission.")
        self.normal_note = note
        self.note = ttk.Label(body, text=note, style="Small.TLabel", justify="left", wraplength=680)
        self.note.grid(
            row=6, column=0, sticky="w", pady=3)
        ttk.Label(body, text="Double-click a frequency row or press Enter to inspect its lower edge. Esc closes this window.",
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
        index = self.image is None and self.book.select() == str(self.index_tab)
        self.note.configure(text=("Profile names describe known file layouts. Traced selectors are software evidence only."
                                  if index else self.normal_note))
        if self.paths is not None:
            self.paths.selection_set(())
        if self.selectors is not None:
            self.selectors.selection_set(())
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
        if index:
            self.status.configure(text="Version index   •   Open a package to check its actual operating ranges",
                                  foreground="#65E0D1")
            self.detail.configure(text="The original 1K-FA uses a separate design. PK5 is the 1.0K Taurus.")
            for label, h in zip(self.cards, r["harmonics"]):
                label.configure(text=f"H{h['order']}   {mhz(h['khz'])} MHz\n—")
            return
        if self.selectors is not None:
            hits = [str(i) for i, group in enumerate(self.groups) if group[2] <= r["khz"] <= group[3]]
            self.selectors.selection_set(hits)
            if hits:
                self.selectors.see(hits[0])
            if not r["stored_ids"]:
                status = "No operating row   •   No selector assigned"
            elif len(r["stored_ids"]) != 1 or not r["selector_words"]:
                status = "No unique selector for these rows"
            else:
                fid = r["stored_ids"][0]
                kind = "Selector" if self.table[1] else "Candidate"
                status = f"{kind} {r['selector_words'][fid]}   •   {path_note(fid)}"
                if not r["cat_ids"]:
                    status += "   •   No CAT match"
        elif not self.supported:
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
            status = f"Stored ID {model} fits drawing   •   {PATHS[model].bands}"
        if model is not None:
            status += f"   •   FLT_{model+1}   •   " + path_label(model)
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

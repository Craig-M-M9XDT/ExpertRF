"""Local-only opt-in and visibility for the AmpSuite remote gateway."""
import tkinter as tk
from tkinter import ttk, messagebox
from remote_gateway import Gateway, HTTP_PORT


class RemotePanel:
    def __init__(self, desk):
        self.desk = desk
        self.gateway = None
        self.window = None
        self.identity = None
        self.single = bool(getattr(desk.station,"single",False))

    def show(self):
        if self.window and self.window.winfo_exists():
            self.window.deiconify()
            self.window.lift()
            return
        w = self.window = tk.Toplevel(self.desk.page)
        w.title("AmpSuite Remote • development preview")
        w.protocol("WM_DELETE_WINDOW", w.withdraw)
        w.resizable(True, False)
        frame = ttk.Frame(w,padding=16)
        frame.pack(fill="both",expand=True)
        self.host = tk.StringVar(w,"127.0.0.1")
        self.port = tk.StringVar(w,str(HTTP_PORT))
        self.peer = tk.StringVar(w,"")
        self.control = tk.BooleanVar(w,False)
        self.raw_control = tk.BooleanVar(w,False)
        self.inputs = []
        for row,(title,var) in enumerate((
                ("Bind IPv4 (local LAN / VPN address)",self.host),
                ("Browser HTTP port",self.port),
                ("SmartSDR client IPv4 (optional)",self.peer))):
            ttk.Label(frame,text=title).grid(row=row,column=0,sticky="w",pady=4)
            entry = ttk.Entry(frame,textvariable=var,width=25)
            entry.grid(row=row,column=1,sticky="ew",padx=(10,0))
            self.inputs.append(entry)
        ttk.Label(frame,text="Use a trusted LAN or encrypted VPN. Do not forward these ports to the internet. Browser token and SPE TCP traffic are not encrypted by AmpSuite.",wraplength=550,justify="left").grid(row=3,column=0,columnspan=2,sticky="w",pady=8)
        detail = ("SmartSDR SPE: TCP 4001. Blank client IP disables raw TCP. Live amplifier USB/LAN only; original 1K-FA remote support is not available."
                  if self.single else "SmartSDR SPE: A = TCP 4001, B = TCP 4002. Blank client IP disables both raw TCP listeners.")
        ttk.Label(frame,text=detail,wraplength=550,justify="left").grid(row=4,column=0,columnspan=2,sticky="w")
        self.start_button = ttk.Button(frame,text="Start remote server",command=self.start)
        self.start_button.grid(row=5,column=0,sticky="w",pady=10)
        self.stop_button = ttk.Button(frame,text="Stop remote server",command=self.stop,state="disabled")
        self.stop_button.grid(row=5,column=1,sticky="e",pady=10)
        self.control_button = ttk.Checkbutton(frame,text="Allow remote control (local authorization)",variable=self.control,command=self.arm,state="disabled")
        self.control_button.grid(row=6,column=0,columnspan=2,sticky="w",pady=3)
        self.raw_button = ttk.Checkbutton(frame,text="Also permit SmartSDR TCP control from selected client IP",variable=self.raw_control,command=self.arm_raw,state="disabled")
        self.raw_button.grid(row=7,column=0,columnspan=2,sticky="w")
        self.status = tk.StringVar(w,"Stopped • no network listeners")
        ttk.Label(frame,textvariable=self.status,wraplength=560,justify="left").grid(row=8,column=0,columnspan=2,sticky="w",pady=10)
        self.token = tk.StringVar(w,"")
        ttk.Label(frame,text="Temporary browser access token").grid(row=9,column=0,sticky="w")
        ttk.Entry(frame,textvariable=self.token,state="readonly",width=34).grid(row=9,column=1,sticky="ew")
        ttk.Button(frame,text="Copy token",command=self.copy_token).grid(row=10,column=1,sticky="e",pady=(6,0))
        frame.columnconfigure(1,weight=1)

    def copy_token(self):
        if self.gateway:
            self.window.clipboard_clear()
            self.window.clipboard_append(self.gateway.hub.token)

    def start(self):
        if self.gateway:
            return
        guard = getattr(self.desk,"remote_start_guard",None)
        if guard and (reason := guard()):
            messagebox.showerror("Remote server",reason,parent=self.window)
            return
        try:
            port = int(self.port.get())
            if not 1024 <= port <= 65535:
                raise ValueError("Choose a browser port from 1024 to 65535")
            self.gateway = Gateway(self.host.get(),port,self.peer.get().strip() or None,roles=("A",) if self.single else ("A","B"))
        except (ValueError,OSError) as exc:
            messagebox.showerror("Remote server",str(exc),parent=self.window)
            return
        self.token.set(self.gateway.hub.token)
        self.identity = self.station_identity()
        self.control.set(False)
        self.raw_control.set(False)
        for widget in self.inputs:
            widget.configure(state="disabled")
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.control_button.configure(state="normal")
        self.raw_button.configure(state="disabled")
        self.show_status()
        self.tick()

    def station_identity(self):
        s=self.desk.station
        return (id(s),s.paired,tuple((r,id(link)) for r,link in s.links.items()))

    def show_status(self):
        if self.gateway:
            label = "CONTROL ENABLED" if self.gateway.hub.control else "MONITOR ONLY"
            if self.desk.bench:
                label += " • SIMULATION"
            self.desk.remote_button.configure(text="Remote • control" if self.gateway.hub.control else "Remote • monitor")
            self.status.set(f"{label}\n{self.gateway.url}"+
                    (("\nSmartSDR TCP: 4001" if self.single else "\nSmartSDR TCP: 4001 (A), 4002 (B)") if self.gateway.raw_addresses else ""))

    def arm(self):
        if not self.gateway:
            return
        gateway = self.gateway
        identity = self.station_identity()
        if self.control.get():
            if not self.desk.station.current() or not messagebox.askyesno(
                    "Authorize remote controls",
                    "Allow the authenticated browser to change amplifier settings? Check the station, "
                    "antenna routing and RF/PTT interlocks at the equipment. Paired remote mode can only request standby. "
                    "Changing local amplifier connections or paired mode revokes permission.",
                    parent=self.window,default="no"):
                self.control.set(False)
        if self.gateway is not gateway:
            return
        if identity != self.station_identity() or not self.desk.station.current():
            self.control.set(False)
        self.raw_control.set(False)
        self.gateway.hub.set_controls(self.control.get())
        self.raw_button.configure(state="normal" if self.control.get() and self.gateway.raw_addresses else "disabled")
        self.identity=self.station_identity()
        self.show_status()

    def arm_raw(self):
        if not self.gateway or not self.control.get():
            self.raw_control.set(False)
            return
        gateway = self.gateway
        identity = self.station_identity()
        if self.raw_control.get() and not messagebox.askyesno(
                "Authorize SmartSDR TCP controls",
                "Raw SPE TCP has no password or encryption. Permit ordinary keys only from the selected "
                "client IP on a trusted isolated LAN or VPN? Never expose the ports publicly.",
                parent=self.window,default="no"):
            self.raw_control.set(False)
        if self.gateway is not gateway:
            return
        if identity != self.station_identity() or not self.control.get():
            self.raw_control.set(False)
        self.gateway.hub.set_controls(self.control.get(), self.raw_control.get())
        self.show_status()

    def tick(self):
        if not self.gateway:
            return
        identity = self.station_identity()
        if identity != self.identity:
            self.control.set(False)
            self.raw_control.set(False)
            self.gateway.hub.set_controls(False)
            self.raw_button.configure(state="disabled")
            self.identity = identity
            self.show_status()
        self.gateway.hub.tick(self.desk.station,simulated=bool(self.desk.bench))

    def stop(self):
        if self.gateway:
            self.gateway.close()
            self.gateway = None
        if self.window and self.window.winfo_exists():
            if self.desk.remote_button.winfo_exists():
                self.desk.remote_button.configure(text="Remote…")
            self.token.set("")
            self.control.set(False)
            self.raw_control.set(False)
            self.status.set("Stopped • no network listeners")
            for widget in self.inputs:
                widget.configure(state="normal")
            self.start_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
            self.control_button.configure(state="disabled")
            self.raw_button.configure(state="disabled")

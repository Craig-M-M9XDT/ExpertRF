"""Local-only opt-in and visibility for the AmpSuite remote gateway."""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from remote_gateway import Gateway
from remote_preferences import RemoteSettings, load_settings, save_settings
from remote_auth import Account, account_path, load_account, save_account


class RemotePanel:
    def __init__(self, desk, settings_path=None, login_path=None):
        self.desk = desk
        self.gateway = None
        self.window = None
        self.identity = None
        self.single = bool(getattr(desk.station,"single",False))
        self.settings_path = settings_path
        self.login_path = login_path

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
        saved = load_settings(self.single,self.settings_path)
        self.host = tk.StringVar(w,saved.host)
        self.port = tk.StringVar(w,str(saved.http_port))
        self.peer = tk.StringVar(w,saved.peer)
        self.amp_a_port = tk.StringVar(w,str(saved.amp_a_port))
        self.amp_b_port = tk.StringVar(w,str(saved.amp_b_port))
        self.control = tk.BooleanVar(w,False)
        self.raw_control = tk.BooleanVar(w,False)
        self.inputs = []
        fields = [("Bind IPv4 (local LAN / VPN address)",self.host),
                  ("Browser HTTP / HTTPS port",self.port),
                  ("SmartSDR client IPv4 (optional)",self.peer),
                  ("SPE TCP port (Amp A)",self.amp_a_port)]
        if not self.single:
            fields.append(("SPE TCP port (Amp B)",self.amp_b_port))
        for row,(title,var) in enumerate(fields):
            ttk.Label(frame,text=title).grid(row=row,column=0,sticky="w",pady=4)
            entry = ttk.Entry(frame,textvariable=var,width=25)
            entry.grid(row=row,column=1,sticky="ew",padx=(10,0))
            self.inputs.append(entry)
        row=len(fields)
        ttk.Label(frame,text="Use a trusted LAN or encrypted VPN. Do not forward these ports to the internet. SPE TCP is not encrypted by AmpSuite. Browser password login requires trusted HTTPS.",wraplength=550,justify="left").grid(row=row,column=0,columnspan=2,sticky="w",pady=8)
        detail = ("Blank client IP disables raw TCP. Live amplifier USB/LAN only; original 1K-FA remote support is not available."
                  if self.single else "Blank client IP disables both raw TCP listeners.")
        ttk.Label(frame,text=detail,wraplength=550,justify="left").grid(row=row+1,column=0,columnspan=2,sticky="w")
        self.save_button=ttk.Button(frame,text="Save connection settings",command=self.save_connection)
        self.save_button.grid(row=row+2,column=0,sticky="w",pady=5)
        self.login_button=ttk.Button(frame,text="Configure browser login",command=self.configure_login)
        self.login_button.grid(row=row+2,column=1,sticky="e",pady=5)
        self.start_button = ttk.Button(frame,text="Start remote server",command=self.start)
        self.start_button.grid(row=row+3,column=0,sticky="w",pady=10)
        self.stop_button = ttk.Button(frame,text="Stop remote server",command=self.stop,state="disabled")
        self.stop_button.grid(row=row+3,column=1,sticky="e",pady=10)
        self.control_button = ttk.Checkbutton(frame,text="Allow remote control (local authorization)",variable=self.control,command=self.arm,state="disabled")
        self.control_button.grid(row=row+4,column=0,columnspan=2,sticky="w",pady=3)
        self.raw_button = ttk.Checkbutton(frame,text="Also permit SmartSDR TCP control from selected client IP",variable=self.raw_control,command=self.arm_raw,state="disabled")
        self.raw_button.grid(row=row+5,column=0,columnspan=2,sticky="w")
        self.status = tk.StringVar(w,"Stopped • no network listeners")
        ttk.Label(frame,textvariable=self.status,wraplength=560,justify="left").grid(row=row+6,column=0,columnspan=2,sticky="w",pady=10)
        self.token = tk.StringVar(w,"")
        self.login_label=tk.StringVar(w,"Temporary browser access token")
        ttk.Label(frame,textvariable=self.login_label).grid(row=row+7,column=0,sticky="w")
        ttk.Entry(frame,textvariable=self.token,state="readonly",show="*",width=34).grid(row=row+7,column=1,sticky="ew")
        self.copy_button=ttk.Button(frame,text="Copy token",command=self.copy_token)
        self.copy_button.grid(row=row+8,column=1,sticky="e",pady=(6,0))
        self.refresh_login_label()
        frame.columnconfigure(1,weight=1)

    def copy_token(self):
        if self.gateway and not self.gateway.login:
            self.window.clipboard_clear()
            self.window.clipboard_append(self.gateway.hub.token)

    def refresh_login_label(self):
        try:
            account=load_account(self.login_path)
            self.login_label.set("HTTPS password-proof login configured" if account else "Temporary browser access token")
            self.copy_button.configure(state="disabled" if account else "normal")
        except (ValueError,OSError):
            self.login_label.set("Invalid login configuration • repair before start")
            self.copy_button.configure(state="disabled")

    def configure_login(self):
        if self.gateway:
            return
        try:
            account=load_account(self.login_path)
        except (ValueError,OSError):
            account=None
        choice=messagebox.askyesnocancel("Browser login",
            "Yes: set or replace a local account and trusted HTTPS certificate.\n"
            "No: remove browser account and return to temporary token mode.\n"
            "Cancel: leave unchanged. Marcus's separate raw SPE connection is unaffected.",
            parent=self.window,default="cancel")
        if choice is None:
            return
        try:
            if not choice:
                if messagebox.askyesno("Remove browser login",
                    "Remove the saved account? Browser access will use a fresh token on the next start.",
                    parent=self.window,default="no"):
                    from pathlib import Path
                    Path(self.login_path or account_path()).unlink(missing_ok=True)
                    self.refresh_login_label()
                return
            username=simpledialog.askstring("Local account","Username",initialvalue=account.username if account else "",parent=self.window)
            if username is None:
                return
            password=simpledialog.askstring("Local account","Passphrase (12–128 printable ASCII characters)",show="*",parent=self.window)
            if password is None:
                return
            confirm=simpledialog.askstring("Local account","Confirm passphrase",show="*",parent=self.window)
            if confirm is None:
                return
            if password != confirm:
                raise ValueError("Passphrases do not match")
            cert=filedialog.askopenfilename(title="Select trusted HTTPS certificate (PEM)",parent=self.window)
            if not cert:
                return
            key=filedialog.askopenfilename(title="Select matching private key (PEM, unencrypted)",parent=self.window)
            if not key:
                return
            save_account(Account.create(username,password,cert,key),self.login_path)
            self.refresh_login_label()
            self.status.set("Browser account saved locally • server stopped")
        except (ValueError,OSError) as exc:
            messagebox.showerror("Browser login",str(exc),parent=self.window)

    def connection_settings(self):
        return RemoteSettings.validated(self.host.get(),self.port.get(),self.peer.get(),
                            self.amp_a_port.get(),self.amp_b_port.get(),single=self.single)

    def save_connection(self):
        if self.gateway:
            return
        try:
            save_settings(self.connection_settings(),self.single,self.settings_path)
        except (ValueError,OSError) as exc:
            messagebox.showerror("Remote settings",str(exc),parent=self.window)
            return
        self.status.set("Saved locally • server stopped")

    def start(self):
        if self.gateway:
            return
        guard = getattr(self.desk,"remote_start_guard",None)
        if guard and (reason := guard()):
            messagebox.showerror("Remote server",reason,parent=self.window)
            return
        try:
            settings = self.connection_settings()
            account = load_account(self.login_path)
            self.gateway = Gateway(settings.host,settings.http_port,settings.peer or None,
                raw_ports=settings.raw_ports(self.single),roles=("A",) if self.single else ("A","B"),account=account)
        except (ValueError,OSError) as exc:
            messagebox.showerror("Remote server",str(exc),parent=self.window)
            return
        try:
            save_settings(settings,self.single,self.settings_path)
        except OSError as exc:
            messagebox.showwarning("Remote settings",
                "Server started, but settings could not be saved: "+str(exc),parent=self.window)
        self.token.set("" if self.gateway.login else self.gateway.hub.token)
        self.login_label.set("HTTPS password-proof login" if self.gateway.login else "Temporary browser access token")
        self.copy_button.configure(state="disabled" if self.gateway.login else "normal")
        self.identity = self.station_identity()
        self.control.set(False)
        self.raw_control.set(False)
        for widget in self.inputs:
            widget.configure(state="disabled")
        self.start_button.configure(state="disabled")
        self.save_button.configure(state="disabled")
        self.login_button.configure(state="disabled")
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
            raw = ", ".join(f"{role} = {address[1]}" for role,address in self.gateway.raw_addresses.items())
            self.status.set(f"{label}\n{self.gateway.url}"+("\nSmartSDR TCP: "+raw if raw else ""))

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
            self.save_button.configure(state="normal")
            self.login_button.configure(state="normal")
            self.refresh_login_label()
            self.stop_button.configure(state="disabled")
            self.control_button.configure(state="disabled")
            self.raw_button.configure(state="disabled")

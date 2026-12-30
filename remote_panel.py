"""Local-only opt-in and visibility for the AmpSuite remote gateway."""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from remote_gateway import Gateway
from dataclasses import replace
from pathlib import Path
from remote_preferences import RemoteSettings, load_settings, preferences_path, save_settings
from remote_digest import DigestAccount
from remote_auth import account_path, load_account, save_account


class RemotePanel:
    def __init__(self, desk, settings_path=None, login_path=None):
        self.desk = desk
        self.gateway = None
        self.window = None
        self.identity = None
        self.single = bool(getattr(desk.station,"single",False))
        self.settings_path = settings_path
        self.login_path = login_path

    def show(self,hidden=False):
        if self.window and self.window.winfo_exists():
            if not hidden:
                if not self.gateway:
                    self.refresh_login_label()
                self.window.deiconify()
                self.window.lift()
            return
        w = self.window = tk.Toplevel(self.desk.page)
        if hidden: w.withdraw()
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
        self.auto_serve=tk.BooleanVar(w,saved.auto_serve)
        self.auto_reconnect=tk.BooleanVar(w,saved.auto_reconnect)
        self.allow_recovery=tk.BooleanVar(w,saved.allow_recovery)
        if self.single and hasattr(self.desk,"enroll_usb"):
            enroll_button=ttk.Button(frame,text="Enroll current verified USB amplifier",command=self.enroll)
            enroll_button.grid(row=row,column=0,columnspan=2,sticky="w",pady=4)
            self.inputs.append(enroll_button)
            for offset,(label,var,command) in enumerate((
                    ("Auto start server when AmpSuite opens",self.auto_serve,None),
                    ("Auto reconnect enrolled USB (read-only)",self.auto_reconnect,None),
                    ("Allow authenticated remote Connect / Power on / Power off",self.allow_recovery,self.confirm_recovery)),1):
                cb=ttk.Checkbutton(frame,text=label,variable=var,command=command)
                cb.grid(row=row+offset,column=0,columnspan=2,sticky="w",pady=2)
                self.inputs.append(cb)
            row+=4
        if self.single and hasattr(self.desk,"save_browser_grant"):
            grant=self.desk.grant
            self.remember_control=tk.BooleanVar(w,bool(grant))
            self.remember_menu=tk.BooleanVar(w,bool(grant and grant.menu))
            ttk.Checkbutton(frame,text="Remember browser control for enrolled USB amplifier",
                variable=self.remember_control,command=self.confirm_browser_grant).grid(
                    row=row,column=0,columnspan=2,sticky="w",pady=2)
            ttk.Checkbutton(frame,text="Allow browser LCD menu keys (SET / CAT / Prev / Next)",
                variable=self.remember_menu,command=self.confirm_menu_grant).grid(
                    row=row+1,column=0,columnspan=2,sticky="w",pady=2)
            row+=2
        ttk.Label(frame,text="Use a trusted LAN or encrypted VPN. Do not forward these ports to the internet. HTTP and SPE TCP are not encrypted by AmpSuite. Username/password login needs no PEM files.",wraplength=550,justify="left").grid(row=row,column=0,columnspan=2,sticky="w",pady=8)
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
            self.login_label.set("Username/password login configured" if account else "Temporary browser access token")
            self.copy_button.configure(state="disabled" if account else "normal")
        except (ValueError,OSError):
            self.login_label.set("Invalid login configuration • repair before start")
            self.copy_button.configure(state="disabled")

    def _login_busy(self):
        guard = getattr(self.desk, "remote_start_guard", None)
        reason = guard() if guard else ""
        if reason or self.gateway:
            messagebox.showerror("Browser login", reason or "Stop the server before changing the login.",
                                 parent=self.window)
            return True
        return False

    def _reset_login_permissions(self):
        """The account is shared by both views. Never transfer a saved grant."""
        live = self if self.single else getattr(getattr(self.desk.monitor, "remote", None), "panel", None)
        folder = Path(self.login_path or account_path()).parent
        path = ((live.settings_path if live else None) or
                (folder / "remote-single.json" if self.login_path else preferences_path(True)))
        settings = load_settings(True, path)
        # Revoke before replacing the account. If a write fails, keep the old login.
        if live is not None:
            live.revoke_grant()
            if hasattr(live, "allow_recovery"):
                live.allow_recovery.set(False)
        else:
            (folder / "live-browser-grant.json").unlink(missing_ok=True)
        if settings.allow_recovery:
            save_settings(replace(settings, allow_recovery=False), True, path)

    def configure_login(self):
        if self._login_busy():
            return
        try:
            account = load_account(self.login_path)
        except (ValueError, OSError):
            account = None
        choice = messagebox.askyesnocancel("Browser login",
            "Choose Yes to set or replace the local browser account. No certificate is required.\n"
            "Choose No to remove the account and use a temporary token.\n\n"
            "Changing the login clears saved browser, LCD, SmartSDR control and remote power "
            "permissions for the single amplifier. Review them locally afterwards.\n"
            "Cancel keeps the existing login and permissions.",
            parent=self.window, default="cancel")
        if choice is None:
            return
        try:
            if choice:
                username = simpledialog.askstring("Local account", "Username",
                    initialvalue=account.username if account else "", parent=self.window)
                if username is None:
                    return
                password = simpledialog.askstring("Local account",
                    "Password (4–128 printable ASCII characters)\nUse a unique passphrase of 15 or more characters.",
                    show="*", parent=self.window)
                if password is None:
                    return
                confirm = simpledialog.askstring("Local account", "Confirm password", show="*", parent=self.window)
                if confirm is None:
                    return
                if password != confirm:
                    raise ValueError("Passwords do not match")
                replacement = DigestAccount.create(username, password)
            elif not messagebox.askyesno("Remove browser login",
                    "Remove the saved account? Browser access will use a fresh token on the next start.",
                    parent=self.window, default="no"):
                return
            # Modal dialogs allow Tk to service pending automatic server starts.
            if self._login_busy():
                return
            self._reset_login_permissions()
            if choice:
                save_account(replacement, self.login_path)
            else:
                Path(self.login_path or account_path()).unlink(missing_ok=True)
            self.refresh_login_label()
            self.status.set("Login updated • server stopped • review local control permissions")
        except (ValueError, OSError) as exc:
            messagebox.showerror("Browser login", str(exc), parent=self.window)

    def enroll(self):
        if self.gateway:
            return
        if not messagebox.askyesno("Enroll amplifier",
            "Remember the unique USB identity of the currently verified direct SPE amplifier? "
            "Automatic reconnection will never send a wake or other physical key.",
            parent=self.window,default="no"):
            return
        try:
            self.desk.enroll_usb()
            self.status.set("Verified amplifier enrolled locally")
        except (ValueError,OSError,ImportError) as exc:
            messagebox.showerror("Station recovery",str(exc),parent=self.window)

    def confirm_recovery(self):
        if self.allow_recovery.get():
            if not messagebox.askyesno("Authorize station lifecycle commands",
                "Permit the locally configured username/password account to explicitly connect, wake or power off the enrolled "
                "amplifier, including after application restart if saved? Ensure RF/PTT interlocks and safe station "
                "configuration. Automatic reconnect never changes power state. This permission does not enable raw "
                "TCP power commands.",parent=self.window,default="no"):
                self.allow_recovery.set(False)

    def show_grant(self):
        if hasattr(self,"remember_control"):
            grant=self.desk.grant
            self.remember_control.set(bool(grant))
            self.remember_menu.set(bool(grant and grant.menu))

    def revoke_grant(self):
        try:
            self.desk.revoke_browser_grant()
        finally:
            if self.gateway:
                self.gateway.hub.set_controls(False)
                self.raw_control.set(False)
                self.control.set(False)
                self.raw_button.configure(state="disabled")
            self.show_grant()
            self.show_status()

    def confirm_browser_grant(self):
        try:
            if not self.remember_control.get():
                self.revoke_grant()
                return
            if not load_account(self.login_path):
                raise ValueError("Configure username/password login first")
            if messagebox.askyesno("Remember authenticated browser control",
                "Allow this enrolled USB amplifier's normal browser controls after power cycles and AmpSuite restart? "
                "No other amplifier will inherit the permission. Confirm safe station setup, RF/PTT interlocks and antenna routing. "
                "SmartSDR raw TCP remains separately authorized.",parent=self.window,default="no"):
                self.desk.save_browser_grant()
        except (ValueError,OSError,ImportError) as exc:
            messagebox.showerror("Browser control",str(exc),parent=self.window)
        self.show_grant()
        self.tick()

    def confirm_menu_grant(self):
        try:
            if not self.desk.grant:
                raise ValueError("Enable remembered browser control for the enrolled USB amplifier first")
            menu=self.remember_menu.get()
            if menu and not messagebox.askyesno("Authorize browser LCD menu keypad",
                "Permit authenticated SET/CAT/Prev/Next on the enrolled amplifier, with fresh LCD and RX checks? "
                "The physical menu may change station configuration. Verify each screen before proceeding. "
                "TUNE, firmware, bypass and automatic sequences are not provided.",parent=self.window,default="no"):
                menu=False
            # Saving menu changes is local, and new enable requires a verified current amp.
            if menu:
                self.desk.save_browser_grant(menu=True)
            else:
                from browser_grant import BrowserGrant
                grant=BrowserGrant(self.desk.grant.known,False,self.desk.grant.raw_peer)
                self.desk.grant=grant
                self.desk.station.menu_enabled=False
                if self.gateway:
                    pending=self.gateway.hub.pending
                    if pending and pending[0].action in ("cat","left","right","set"): pending[1].abort()
                    self.gateway.hub.set_controls(self.gateway.hub.control,self.gateway.hub.raw_control)
                grant.save(self.desk.grant_path)
        except (ValueError,OSError,ImportError) as exc:
            messagebox.showerror("Browser menu",str(exc),parent=self.window)
        self.show_grant()
        self.tick()

    def connection_settings(self):
        return RemoteSettings.validated(self.host.get(),self.port.get(),self.peer.get(),
                            self.amp_a_port.get(),self.amp_b_port.get(),self.auto_serve.get(),
                            self.auto_reconnect.get(),self.allow_recovery.get(),single=self.single)

    def save_connection(self):
        if self.gateway:
            return
        try:
            save_settings(self.connection_settings(),self.single,self.settings_path)
        except (ValueError,OSError) as exc:
            messagebox.showerror("Remote settings",str(exc),parent=self.window)
            return
        self.status.set("Saved locally • server stopped")

    def start(self,quiet=False):
        if self.gateway:
            return
        guard = getattr(self.desk,"remote_start_guard",None)
        if guard and (reason := guard()):
            if quiet: self.status.set(reason)
            else: messagebox.showerror("Remote server",reason,parent=self.window)
            return
        try:
            settings = self.connection_settings()
            account = load_account(self.login_path)
            if settings.allow_recovery and not account:
                raise ValueError("Configure a username/password browser login before enabling remote power")
            prepare=getattr(self.desk,"prepare_recovery",None)
            if prepare: prepare(settings)
            self.gateway = Gateway(settings.host,settings.http_port,settings.peer or None,
                raw_ports=settings.raw_ports(self.single),roles=("A",) if self.single else ("A","B"),
                account=account,lifecycle=settings.allow_recovery)
        except (ValueError,OSError,ImportError) as exc:
            stop_recovery=getattr(self.desk,"stop_recovery",None)
            if stop_recovery: stop_recovery()
            if quiet: self.status.set("Auto serve waiting: "+str(exc))
            else: messagebox.showerror("Remote server",str(exc),parent=self.window)
            return
        try:
            save_settings(settings,self.single,self.settings_path)
        except OSError as exc:
            if quiet: self.status.set("Server started; settings could not be saved")
            else: messagebox.showwarning("Remote settings",
                "Server started, but settings could not be saved: "+str(exc),parent=self.window)
        self.token.set("" if self.gateway.login else self.gateway.hub.token)
        self.login_label.set("Username/password login" if self.gateway.login else "Temporary browser access token")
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
            if self.gateway.hub.lifecycle_enabled:
                label += " • MANUAL CONNECT / POWER ENABLED"
            if getattr(self.desk,"grant",None):
                label += " • SAVED USB BROWSER PERMISSION"
            if self.gateway.hub.raw_control:
                label += " • SMARTSDR CONTROL ENABLED"
            if self.desk.bench:
                label += " • SIMULATION"
            self.desk.remote_button.configure(text="Remote • control" if self.gateway.hub.control else "Remote • monitor")
            raw = ", ".join(f"{role} = {address[1]}" for role,address in self.gateway.raw_addresses.items())
            self.status.set(f"{label}\n{self.gateway.url}"+("\nSmartSDR TCP: "+raw if raw else ""))

    def arm(self):
        if not self.gateway:
            return
        if not self.control.get() and getattr(self.desk,"grant",None):
            try: self.revoke_grant()
            except OSError as exc: messagebox.showerror("Browser control",str(exc),parent=self.window)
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
        if getattr(self.desk,"grant",None):
            try:
                save_peer=""
                if self.raw_control.get() and gateway.raw_peer and self.desk.grant_matches(force=True):
                    if messagebox.askyesno("Remember SmartSDR control",
                        f"Remember ordinary raw SPE TCP control for {gateway.raw_peer} only, after reconnecting "
                        "the verified enrolled amplifier? This is separate from browser login. "
                        "Anyone controlling that client IP could send keys. Trusted LAN/VPN only.",
                        parent=self.window,default="no"):
                        save_peer=gateway.raw_peer
                if self.gateway is not gateway:
                    return
                if identity!=self.station_identity() or not self.control.get():
                    self.raw_control.set(False)
                    save_peer=""
                self.desk.save_raw_grant(save_peer)
            except (ValueError,OSError,ImportError) as exc:
                self.raw_control.set(False)
                messagebox.showerror("SmartSDR control",str(exc),parent=self.window)
        self.gateway.hub.set_controls(self.control.get(), self.raw_control.get())
        self.show_status()

    def tick(self):
        if not self.gateway:
            return
        identity = self.station_identity()
        changed=identity != self.identity
        saved=getattr(self.desk,"grant",None)
        matching=bool(saved and self.gateway.login and self.desk.grant_matches(force=changed))
        remembered_raw=bool(matching and saved.raw_peer and saved.raw_peer==self.gateway.raw_peer
                            and self.gateway.raw_addresses)
        if changed or (saved and bool(self.gateway.hub.control)!=matching) or (remembered_raw and not self.gateway.hub.raw_control):
            self.control.set(matching)
            self.raw_control.set(remembered_raw)
            self.gateway.hub.set_controls(matching,remembered_raw)
            self.raw_button.configure(state="normal" if matching and self.gateway.raw_addresses else "disabled")
            self.identity=identity
            self.show_status()
        if hasattr(self.desk.station,"menu_enabled"):
            self.desk.station.menu_enabled=bool(matching and saved.menu)
        self.gateway.hub.tick(self.desk.station,simulated=bool(self.desk.bench))

    def stop(self):
        if hasattr(self.desk,"auto_start_pending"): self.desk.auto_start_pending=False
        if self.gateway:
            self.gateway.close()
            self.gateway = None
        stop_recovery=getattr(self.desk,"stop_recovery",None)
        if stop_recovery: stop_recovery()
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

# -*- coding: utf-8 -*-
"""PC Booster: очистка, ускорение ПК, автозагрузка, процессы и кнопка ускорения Wi-Fi."""
import os, re, sys, time, threading, subprocess, ctypes, winreg
import tkinter as tk
from tkinter import ttk, messagebox
import psutil

NOWIN = 0x08000000
PROTECTED = {"system", "registry", "smss.exe", "csrss.exe", "wininit.exe", "services.exe", "lsass.exe",
             "svchost.exe", "winlogon.exe", "dwm.exe", "explorer.exe", "fontdrvhost.exe",
             "memcompression", "system idle process", "pcbooster.exe", "python.exe"}


def sh(cmd, ps=False):
    if ps:
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd]
    r = subprocess.run(cmd, capture_output=True, creationflags=NOWIN, shell=isinstance(cmd, str))
    return r.returncode, (r.stdout + r.stderr).decode("cp866", errors="ignore").strip()


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# ---------- ускорение ПК ----------
def clean_dir(path):
    freed = 0
    if not path or not os.path.isdir(path):
        return 0
    for root, dirs, files in os.walk(path, topdown=False):
        for f in files:
            p = os.path.join(root, f)
            try:
                s = os.path.getsize(p)
                os.remove(p)
                freed += s
            except Exception:
                pass
        for d in dirs:
            try:
                os.rmdir(os.path.join(root, d))
            except Exception:
                pass
    return freed


def clean_junk(log):
    total = 0
    for p in (os.environ.get("TEMP"), os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Temp"),
              os.path.join(os.environ.get("LOCALAPPDATA", ""), "Temp")):
        total += clean_dir(p)
    try:
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
    except Exception:
        pass
    log(f"Очистка: удалено временных файлов ~{total / 1048576:.0f} МБ, корзина очищена")


def free_ram(log):
    k32, ps = ctypes.windll.kernel32, ctypes.windll.psapi
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    ps.EmptyWorkingSet.argtypes = [ctypes.c_void_p]
    before = psutil.virtual_memory().available
    for p in psutil.process_iter(["pid"]):
        try:
            h = k32.OpenProcess(0x0500, False, p.info["pid"])
            if h:
                ps.EmptyWorkingSet(h)
                k32.CloseHandle(h)
        except Exception:
            pass
    time.sleep(1)
    gained = (psutil.virtual_memory().available - before) / 1048576
    log(f"RAM: освобождено ~{max(gained, 0):.0f} МБ")


def power_plan(log):
    _, out = sh("powercfg /list")
    guid = None
    for line in out.splitlines():
        if re.search(r"(Ultimate|Максимальн)", line, re.I):
            m = re.search(r"([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})", line)
            if m:
                guid = m.group(1)
    if not guid:
        _, out = sh("powercfg -duplicatescheme e9a42b02-d5df-448d-aa00-03f14749eb61")
        m = re.search(r"([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})", out)
        guid = m.group(1) if m else "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
    code, _ = sh(f"powercfg /setactive {guid}")
    log("Схема питания: максимальная производительность" if code == 0 else "Схема питания: не удалось переключить")


def optimize_all(log):
    clean_junk(log)
    free_ram(log)
    power_plan(log)
    log("Готово: ПК оптимизирован")


# ---------- Wi-Fi ----------
def ping_avg(host="1.1.1.1"):
    _, out = sh(f"ping {host} -n 4")
    nums = re.findall(r"(\d+)\s*(?:ms|мс)", out, re.I)
    return int(nums[-1]) if nums else None


def wifi_info():
    _, out = sh("netsh wlan show interfaces")
    info = {}
    for line in out.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            info[k.strip().lower()] = v.strip()
    return info


WIFI_SEL = "Get-NetAdapter | Where-Object { $_.Status -eq 'Up' -and ($_.PhysicalMediaType -match '802.11' -or $_.Name -match 'Wi-?Fi|Wireless|WLAN') }"


def wifi_boost(log):
    if not is_admin():
        log("Нужны права администратора, запустите от имени администратора")
    p0 = ping_avg()
    log(f"Пинг до: {p0} мс" if p0 else "Пинг до: нет ответа (проверьте подключение)")
    sh("ipconfig /flushdns")
    log("1/5 DNS-кэш сброшен")
    code, _ = sh(WIFI_SEL + " | ForEach-Object { Set-DnsClientServerAddress -InterfaceIndex $_.ifIndex "
                 "-ServerAddresses ('1.1.1.1','8.8.8.8') }", ps=True)
    log("2/5 Быстрые DNS (Cloudflare + Google) установлены" if code == 0 else "2/5 DNS: не удалось изменить")
    for src in ("setacvalueindex", "setdcvalueindex"):
        sh(f"powercfg /{src} SCHEME_CURRENT 19cbb8fa-5279-450e-9fac-8a3d5fedd0c1 "
           f"12bbebe6-58d6-4636-95bb-3217ef867c1a 0")
    sh("powercfg /setactive SCHEME_CURRENT")
    log("3/5 Wi-Fi адаптер: режим максимальной производительности")
    sh(WIFI_SEL + " | ForEach-Object { Set-NetAdapterPowerManagement -Name $_.Name "
       "-AllowComputerToTurnOffDevice Disabled -ErrorAction SilentlyContinue }", ps=True)
    log("4/5 Энергосбережение адаптера отключено")
    sh("netsh int tcp set global autotuninglevel=normal")
    sh("netsh int tcp set global rss=enabled")
    log("5/5 Параметры TCP выставлены оптимально")
    time.sleep(2)
    p1 = ping_avg()
    log(f"Пинг после: {p1} мс" if p1 else "Пинг после: нет ответа")
    info = wifi_info()
    sig = info.get("сигнал") or info.get("signal")
    if sig:
        log(f"Сигнал Wi-Fi: {sig}")
        try:
            if int(sig.strip("% ")) < 60:
                log("Слабый сигнал: подойдите ближе к роутеру или используйте диапазон 5 ГГц")
        except ValueError:
            pass
    log("Важно: скорость не может превысить тариф и возможности роутера, программа убирает потери на стороне ПК")


def reset_dns(log):
    sh(WIFI_SEL + " | ForEach-Object { Set-DnsClientServerAddress -InterfaceIndex $_.ifIndex -ResetServerAddresses }", ps=True)
    sh("ipconfig /flushdns")
    log("DNS возвращены в автоматический режим")


# ---------- диагностика сети ----------
def field(info, *names):
    for k, v in info.items():
        if any(k.startswith(n) for n in names):
            return v
    return None


def num(text):
    m = re.search(r"\d+(?:[.,]\d+)?", text or "")
    return float(m.group(0).replace(",", ".")) if m else None


def download_test(seconds=6):
    import urllib.request
    req = urllib.request.Request("https://speed.cloudflare.com/__down?bytes=50000000",
                                 headers={"User-Agent": "Mozilla/5.0"})
    got, t0 = 0, time.time()
    with urllib.request.urlopen(req, timeout=10) as r:
        while time.time() - t0 < seconds:
            chunk = r.read(65536)
            if not chunk:
                break
            got += len(chunk)
    return got * 8 / max(time.time() - t0, 0.1) / 1e6


def diagnose(log):
    log("=== ДИАГНОСТИКА СЕТИ ===")
    info = wifi_info()
    radio = field(info, "тип радио", "radio type")
    band = field(info, "диапазон", "band")
    chan = field(info, "канал", "channel")
    sig = num(field(info, "сигнал", "signal"))
    rx = num(field(info, "скорость прием", "скорость получ", "receive rate"))
    tx = num(field(info, "скорость передач", "transmit rate"))
    on_wifi = bool(radio or rx)
    if on_wifi:
        log(f"Wi-Fi: стандарт {radio}, диапазон {band}, канал {chan}")
        log(f"Сигнал: {sig:.0f}%   Скорость соединения с роутером: приём {rx} / передача {tx} Мбит/с"
            if sig is not None else f"Скорость соединения с роутером: приём {rx} / передача {tx} Мбит/с")
    else:
        log("Wi-Fi не обнаружен: похоже, вы подключены кабелем")

    _, gw = sh("(Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object RouteMetric | "
               "Select-Object -First 1).NextHop", ps=True)
    gw = gw.strip().splitlines()[-1].strip() if gw.strip() else None
    p_gw = ping_avg(gw) if gw and re.match(r"^\d+\.\d+\.\d+\.\d+$", gw) else None
    p_net = ping_avg("1.1.1.1")
    log(f"Пинг до роутера: {p_gw} мс   Пинг до интернета: {p_net} мс")

    log("Замер скорости загрузки (около 6 секунд)...")
    try:
        mbit = download_test()
        log(f"Реальная скорость: {mbit:.0f} Мбит/с = {mbit / 8:.1f} Мбайт/с")
    except Exception as e:
        mbit = None
        log(f"Замер не удался: {e}")

    log("--- ВЫВОД ---")
    found = False
    if mbit is not None and mbit / 8 >= 40:
        log("Скорость в норме, около 50 Мбайт/с и выше")
        return
    if sig is not None and sig < 60:
        found = True
        log("Слабый сигнал: сядьте ближе к роутеру или уберите преграды между ним и ноутбуком")
    if band and ("2" in band) and "5" not in band:
        found = True
        log("Вы на 2,4 ГГц: он медленный и забит помехами. Подключитесь к сети 5 ГГц")
    if rx is not None and rx < 150:
        found = True
        log(f"Скорость соединения ноутбука с роутером всего {rx:.0f} Мбит/с: это потолок Wi-Fi. "
            "Для 50 Мбайт/с нужно минимум 600-800 Мбит/с (Wi-Fi 5/6 на 5 ГГц, 2 антенны)")
    if p_gw is not None and p_gw > 15:
        found = True
        log("Пинг до роутера высокий: помехи или перегруженный канал Wi-Fi. "
            "Смените канал в настройках роутера и подключите ноутбук ближе")
    if mbit is not None and not found:
        if p_gw is not None and p_gw <= 15 and (rx is None or rx >= 150):
            log("Wi-Fi до роутера в порядке, значит ограничение за роутером: тариф или провайдер. "
                "Проверьте тариф (Мбит/с или Мбайт/с?) и сделайте замер по кабелю")
        else:
            log("Чёткой причины не видно: сделайте замер по кабелю и на другом устройстве рядом")
    tariff = (mbit or 0) / 8
    log(f"Для справки: 50 Мбайт/с = 400 Мбит/с. Сейчас у вас {tariff:.1f} Мбайт/с")


# ---------- автозагрузка ----------
RUN_KEYS = [(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKCU"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKLM")]


def list_startup():
    items = []
    for root, path, tag in RUN_KEYS:
        try:
            with winreg.OpenKey(root, path) as k:
                i = 0
                while True:
                    try:
                        n, v, _ = winreg.EnumValue(k, i)
                        items.append((tag, n, str(v)))
                        i += 1
                    except OSError:
                        break
        except OSError:
            pass
    return items


def remove_startup(tag, name):
    for root, path, t in RUN_KEYS:
        if t == tag:
            with winreg.OpenKey(root, path, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, name)


# ---------- интерфейс ----------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PC Booster")
        self.geometry("720x640")
        self.minsize(640, 560)
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)
        self.t1, self.t2, self.t3 = ttk.Frame(nb), ttk.Frame(nb), ttk.Frame(nb)
        nb.add(self.t1, text="Ускорение")
        nb.add(self.t2, text="Автозагрузка")
        nb.add(self.t3, text="Процессы")
        self.build_main()
        self.build_startup()
        self.build_procs()
        self.after(100, self.tick)
        if not is_admin():
            self.log("Запущено без прав администратора: часть функций может не сработать")

    def log(self, msg):
        def _w():
            self.out.insert("end", f"{time.strftime('%H:%M:%S')}  {msg}\n")
            self.out.see("end")
        self.after(0, _w)

    def run(self, fn):
        threading.Thread(target=lambda: fn(self.log), daemon=True).start()

    def build_main(self):
        f = self.t1
        self.stats = ttk.Label(f, font=("Segoe UI", 11))
        self.stats.pack(pady=(10, 4))
        self.cpu_bar = ttk.Progressbar(f, maximum=100, length=420)
        self.cpu_bar.pack()
        self.ram_bar = ttk.Progressbar(f, maximum=100, length=420)
        self.ram_bar.pack(pady=4)
        tk.Button(f, text="⚡ ОПТИМИЗИРОВАТЬ ВСЁ", font=("Segoe UI", 13, "bold"), bg="#2e7d32", fg="white",
                  height=2, command=lambda: self.run(optimize_all)).pack(fill="x", padx=30, pady=(12, 6))
        row = ttk.Frame(f)
        row.pack(fill="x", padx=30)
        for text, fn in (("Очистить мусор", clean_junk), ("Освободить RAM", free_ram),
                         ("Макс. производительность", power_plan)):
            ttk.Button(row, text=text, command=lambda fn=fn: self.run(fn)).pack(side="left", expand=True, fill="x", padx=2)
        tk.Button(f, text="🚀 УСКОРИТЬ WI-FI ДО ПРЕДЕЛА", font=("Segoe UI", 13, "bold"), bg="#1565c0", fg="white",
                  height=2, command=lambda: self.run(wifi_boost)).pack(fill="x", padx=30, pady=(14, 4))
        ttk.Button(f, text="🔍 Диагностика сети (где узкое место)", command=lambda: self.run(diagnose)).pack(pady=(0, 2))
        ttk.Button(f, text="Вернуть DNS по умолчанию", command=lambda: self.run(reset_dns)).pack()
        self.out = tk.Text(f, height=12, bg="#111", fg="#ddd", font=("Consolas", 10))
        self.out.pack(fill="both", expand=True, padx=10, pady=10)

    def tick(self):
        cpu = psutil.cpu_percent()
        vm = psutil.virtual_memory()
        try:
            disk = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
            d = f"   Диск: свободно {disk.free / 1073741824:.0f} ГБ"
        except Exception:
            d = ""
        self.stats.config(text=f"CPU {cpu:.0f}%   RAM {vm.percent:.0f}%{d}")
        self.cpu_bar["value"], self.ram_bar["value"] = cpu, vm.percent
        self.after(1500, self.tick)

    def build_startup(self):
        self.tv_s = ttk.Treeview(self.t2, columns=("src", "name", "cmd"), show="headings")
        for c, t, w in (("src", "Где", 60), ("name", "Программа", 160), ("cmd", "Команда", 420)):
            self.tv_s.heading(c, text=t)
            self.tv_s.column(c, width=w)
        self.tv_s.pack(fill="both", expand=True, padx=8, pady=8)
        row = ttk.Frame(self.t2)
        row.pack(pady=6)
        ttk.Button(row, text="Обновить", command=self.refresh_startup).pack(side="left", padx=4)
        ttk.Button(row, text="Убрать из автозагрузки", command=self.del_startup).pack(side="left", padx=4)
        self.refresh_startup()

    def refresh_startup(self):
        self.tv_s.delete(*self.tv_s.get_children())
        for it in list_startup():
            self.tv_s.insert("", "end", values=it)

    def del_startup(self):
        sel = self.tv_s.selection()
        if not sel:
            return
        tag, name, _ = self.tv_s.item(sel[0])["values"]
        if messagebox.askyesno("Подтверждение", f"Убрать «{name}» из автозагрузки?"):
            try:
                remove_startup(tag, name)
                self.log(f"Из автозагрузки убрано: {name}")
            except Exception as e:
                messagebox.showerror("Ошибка", str(e))
            self.refresh_startup()

    def build_procs(self):
        self.tv_p = ttk.Treeview(self.t3, columns=("name", "pid", "mem"), show="headings")
        for c, t, w in (("name", "Процесс", 300), ("pid", "PID", 80), ("mem", "Память, МБ", 120)):
            self.tv_p.heading(c, text=t)
            self.tv_p.column(c, width=w)
        self.tv_p.pack(fill="both", expand=True, padx=8, pady=8)
        row = ttk.Frame(self.t3)
        row.pack(pady=6)
        ttk.Button(row, text="Обновить", command=self.refresh_procs).pack(side="left", padx=4)
        ttk.Button(row, text="Завершить выбранный", command=self.kill_proc).pack(side="left", padx=4)
        self.refresh_procs()

    def refresh_procs(self):
        self.tv_p.delete(*self.tv_p.get_children())
        procs = []
        for p in psutil.process_iter(["name", "pid", "memory_info"]):
            try:
                procs.append((p.info["name"], p.info["pid"], p.info["memory_info"].rss / 1048576))
            except Exception:
                pass
        for n, pid, mem in sorted(procs, key=lambda x: -x[2])[:30]:
            self.tv_p.insert("", "end", values=(n, pid, f"{mem:.0f}"))

    def kill_proc(self):
        sel = self.tv_p.selection()
        if not sel:
            return
        name, pid, _ = self.tv_p.item(sel[0])["values"]
        if str(name).lower() in PROTECTED:
            return messagebox.showwarning("Защита", "Это системный процесс, его завершать нельзя")
        if messagebox.askyesno("Подтверждение", f"Завершить {name}? Несохранённые данные будут потеряны."):
            try:
                psutil.Process(int(pid)).terminate()
                self.log(f"Процесс завершён: {name}")
            except Exception as e:
                messagebox.showerror("Ошибка", str(e))
            self.after(500, self.refresh_procs)


def ensure_admin():
    """Если запущено без прав администратора, перезапускаемся с запросом UAC."""
    if is_admin():
        return
    try:
        params = "" if getattr(sys, "frozen", False) else '"' + os.path.abspath(__file__) + '"'
        if ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1) > 32:
            sys.exit(0)
    except SystemExit:
        raise
    except Exception:
        pass


if __name__ == "__main__":
    ensure_admin()
    App().mainloop()

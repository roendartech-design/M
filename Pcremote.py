import os
import sys
import socket
import secrets
import threading
import subprocess
import time
import tkinter as tk
import winreg
import ctypes

from flask import Flask, request, jsonify, render_template_string, redirect


# ============================================================
# CONFIG
# ============================================================

APP_NAME = "PapaPCRemote"
PORT = 8765

APP_DIR = os.path.join(
    os.environ.get("APPDATA", ""),
    APP_NAME
)

os.makedirs(APP_DIR, exist_ok=True)

PIN_FILE = os.path.join(APP_DIR, "pin.txt")


# ============================================================
# PIN
# ============================================================

if os.path.exists(PIN_FILE):
    with open(PIN_FILE, "r", encoding="utf-8") as f:
        PIN = f.read().strip()
else:
    PIN = str(secrets.randbelow(900000) + 100000)

    with open(PIN_FILE, "w", encoding="utf-8") as f:
        f.write(PIN)


# ============================================================
# FLASK
# ============================================================

app = Flask(__name__)


# ============================================================
# GLOBAL STATE
# ============================================================

root = None
lock_window = None

pc_locked = False

state_lock = threading.Lock()

logged_in_tokens = set()


# ============================================================
# LOCAL IP
# ============================================================

def get_local_ip():
    try:
        sock = socket.socket(
            socket.AF_INET,
            socket.SOCK_DGRAM
        )

        sock.connect(
            ("1.1.1.1", 80)
        )

        ip = sock.getsockname()[0]

        sock.close()

        return ip

    except Exception:
        return "127.0.0.1"


# ============================================================
# WINDOWS STARTUP
# ============================================================

def install_startup():

    try:

        key_path = (
            r"Software\Microsoft\Windows"
            r"\CurrentVersion\Run"
        )

        if getattr(
            sys,
            "frozen",
            False
        ):

            command = (
                f'"{os.path.abspath(sys.executable)}"'
            )

        else:

            python_exe = sys.executable

            if python_exe.lower().endswith(
                "python.exe"
            ):

                python_exe = (
                    python_exe[:-10]
                    + "pythonw.exe"
                )

            command = (
                f'"{python_exe}" '
                f'"{os.path.abspath(__file__)}"'
            )

        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            key_path,
            0,
            winreg.KEY_SET_VALUE
        )

        winreg.SetValueEx(
            key,
            APP_NAME,
            0,
            winreg.REG_SZ,
            command
        )

        winreg.CloseKey(key)

        return True

    except Exception:

        return False


# ============================================================
# AUTHENTICATION
# ============================================================

def authenticated():

    token = request.cookies.get(
        "papa_session"
    )

    if not token:
        return False

    return token in logged_in_tokens


# ============================================================
# STATUS
# ============================================================

def is_locked():

    with state_lock:
        return pc_locked


# ============================================================
# UNLOCK
# ============================================================

def unlock_pc():

    global lock_window
    global pc_locked

    with state_lock:

        window = lock_window

        lock_window = None

        pc_locked = False

    if window is not None:

        try:
            window.destroy()

        except Exception:
            pass


# ============================================================
# LOCK SCREEN
# ============================================================

def lock_pc():

    global lock_window
    global pc_locked

    with state_lock:

        if lock_window is not None:
            return

        pc_locked = True

        window = tk.Toplevel(root)

        lock_window = window

    window.configure(
        bg="black"
    )

    window.attributes(
        "-fullscreen",
        True
    )

    window.attributes(
        "-topmost",
        True
    )

    window.overrideredirect(
        True
    )

    window.protocol(
        "WM_DELETE_WINDOW",
        lambda: None
    )

    # Emergency unlock
    window.bind(
        "<Shift-KeyPress-3>",
        lambda event: unlock_pc()
    )

    frame = tk.Frame(
        window,
        bg="black"
    )

    frame.pack(
        expand=True,
        fill="both"
    )

    # Red bar
    tk.Frame(
        frame,
        bg="#8b0000",
        height=6
    ).pack(
        fill="x",
        pady=(100, 45)
    )

    # Title
    tk.Label(
        frame,
        text="PC LOCKED BY PAPA",
        font=("Arial", 44, "bold"),
        fg="#ff2020",
        bg="black"
    ).pack(
        pady=20
    )

    # Message
    tk.Label(
        frame,
        text="Go to sleep 😴",
        font=("Arial", 34, "bold"),
        fg="white",
        bg="black"
    ).pack(
        pady=15
    )

    # Info
    tk.Label(
        frame,
        text="This PC is currently locked.",
        font=("Arial", 17),
        fg="#777777",
        bg="black"
    ).pack(
        pady=20
    )

    # Emergency information
    tk.Label(
        frame,
        text="Emergency unlock: Shift + 3",
        font=("Arial", 13),
        fg="#555555",
        bg="black"
    ).pack(
        pady=15
    )

    window.focus_force()
    window.lift()


# ============================================================
# LOCK + SHUTDOWN
# ============================================================

def shutdown_after_10_seconds():

    root.after(
        0,
        lock_pc
    )

    time.sleep(10)

    subprocess.Popen(
        [
            "shutdown",
            "/s",
            "/t",
            "0"
        ],
        creationflags=subprocess.CREATE_NO_WINDOW
    )


# ============================================================
# GLOBAL SHIFT + 3
# ============================================================

def emergency_hotkey():

    user32 = ctypes.windll.user32

    MOD_SHIFT = 0x0004
    VK_3 = 0x33

    HOTKEY_ID = 12345

    registered = user32.RegisterHotKey(
        None,
        HOTKEY_ID,
        MOD_SHIFT,
        VK_3
    )

    if not registered:
        return

    class MSG(ctypes.Structure):

        _fields_ = [
            ("hwnd", ctypes.c_void_p),
            ("message", ctypes.c_uint),
            ("wParam", ctypes.c_size_t),
            ("lParam", ctypes.c_ssize_t),
            ("time", ctypes.c_uint),
            ("pt_x", ctypes.c_long),
            ("pt_y", ctypes.c_long),
        ]

    msg = MSG()

    while True:

        result = user32.GetMessageW(
            ctypes.byref(msg),
            None,
            0,
            0
        )

        if result <= 0:
            break

        if (
            msg.message == 0x0312
            and msg.wParam == HOTKEY_ID
        ):

            root.after(
                0,
                unlock_pc
            )

    user32.UnregisterHotKey(
        None,
        HOTKEY_ID
    )


# ============================================================
# LOGIN PAGE
# ============================================================

LOGIN_HTML = """
<!DOCTYPE html>

<html>

<head>

<meta name="viewport"
content="width=device-width,initial-scale=1">

<title>Papa Control</title>

<style>

* {
    box-sizing: border-box;
}

body {

    margin: 0;

    min-height: 100vh;

    display: flex;

    justify-content: center;

    align-items: center;

    background:
        radial-gradient(
            circle at top,
            #300000,
            #050000 65%
        );

    color: white;

    font-family: Arial;
}

.card {

    width: 90%;

    max-width: 420px;

    padding: 35px;

    background:
        rgba(10,0,0,.95);

    border:
        1px solid #700000;

    border-radius: 25px;

    box-shadow:
        0 0 40px
        rgba(180,0,0,.3);

    text-align: center;
}

h1 {

    color: #ff2020;

    letter-spacing: 3px;
}

input {

    width: 100%;

    padding: 15px;

    margin-top: 20px;

    border-radius: 12px;

    border: 1px solid #700000;

    background: #090000;

    color: white;

    text-align: center;

    font-size: 20px;

    outline: none;
}

button {

    width: 100%;

    padding: 15px;

    margin-top: 15px;

    border: 0;

    border-radius: 12px;

    background:
        linear-gradient(
            135deg,
            #b00000,
            #500000
        );

    color: white;

    font-weight: bold;

    font-size: 17px;
}

</style>

</head>

<body>

<div class="card">

<h1>🔴 PAPA CONTROL</h1>

<p>Enter your PC PIN</p>

<form method="POST"
action="/login">

<input
type="password"
name="pin"
placeholder="PIN"
inputmode="numeric"
required
>

<button>
ENTER
</button>

</form>

</div>

</body>

</html>
"""


# ============================================================
# DASHBOARD
# ============================================================

DASHBOARD_HTML = """
<!DOCTYPE html>

<html>

<head>

<meta name="viewport"
content="width=device-width,initial-scale=1">

<title>Papa Control</title>

<style>

* {
    box-sizing: border-box;
}

body {

    margin: 0;

    min-height: 100vh;

    display: flex;

    justify-content: center;

    align-items: center;

    padding: 20px;

    background:
        radial-gradient(
            circle at top,
            #300000,
            #080000 45%,
            #020202
        );

    color: white;

    font-family: Arial;
}

.container {

    width: 100%;

    max-width: 520px;

    padding: 28px;

    border-radius: 25px;

    background:
        linear-gradient(
            145deg,
            rgba(35,0,0,.96),
            rgba(5,5,5,.97)
        );

    border:
        1px solid
        rgba(255,0,0,.35);

    box-shadow:
        0 0 45px
        rgba(150,0,0,.25);
}

.header {

    text-align: center;

    margin-bottom: 25px;
}

.logo {

    font-size: 42px;
}

h1 {

    margin: 5px 0;

    letter-spacing: 3px;

    font-size: 25px;
}

.subtitle {

    color: #666;

    font-size: 13px;
}

.status {

    padding: 20px;

    border-radius: 17px;

    background:
        rgba(255,255,255,.035);

    border:
        1px solid
        rgba(255,255,255,.07);

    margin-bottom: 20px;
}

.status-row {

    display: flex;

    justify-content: space-between;

    padding: 7px 0;

    font-size: 15px;
}

.status-label {

    color: #777;
}

.online,
.unlocked {

    color: #36ff6b;

    font-weight: bold;
}

.locked {

    color: #ff2020;

    font-weight: bold;
}

.offline {

    color: #777;

    font-weight: bold;
}

button {

    width: 100%;

    padding: 18px;

    margin: 7px 0;

    border: none;

    border-radius: 15px;

    color: white;

    font-size: 17px;

    font-weight: bold;

    cursor: pointer;
}

.lock {

    background:
        linear-gradient(
            135deg,
            #b00000,
            #530000
        );
}

.unlock {

    background:
        linear-gradient(
            135deg,
            #242424,
            #101010
        );

    border:
        1px solid #700000;
}

.shutdown {

    background:
        linear-gradient(
            135deg,
            #220000,
            #080000
        );

    border:
        1px solid #700000;
}

.logout {

    background: #111;

    color: #777;
}

.countdown {

    display: none;

    text-align: center;

    margin: 15px 0;

    padding: 15px;

    border-radius: 15px;

    background:
        rgba(150,0,0,.15);

    border:
        1px solid #700000;

    color: #ff3030;

    font-weight: bold;
}

.footer {

    text-align: center;

    color: #555;

    font-size: 11px;

    margin-top: 15px;
}

</style>

</head>

<body>

<div class="container">

<div class="header">

<div class="logo">
🔴
</div>

<h1>
PAPA CONTROL
</h1>

<div class="subtitle">
LOCAL PC REMOTE
</div>

</div>


<div class="status">

<div class="status-row">

<span class="status-label">
Connection
</span>

<span
id="connection"
class="online">

● ONLINE

</span>

</div>


<div class="status-row">

<span class="status-label">
PC State
</span>

<span
id="pcstate"
class="unlocked">

🔓 UNLOCKED

</span>

</div>


<div class="status-row">

<span class="status-label">
Address
</span>

<span>
{{ ip }}
</span>

</div>

</div>


<div
id="countdown"
class="countdown">

🔴 PC LOCKED BY PAPA<br>

😴 Go to sleep<br><br>

Shutting down in

<span id="seconds">
10
</span>

seconds...

</div>


<button
class="lock"
onclick="lockPC()">

🔒 LOCK PC

</button>


<button
class="unlock"
onclick="unlockPC()">

🔓 UNLOCK PC

</button>


<button
class="shutdown"
onclick="lockShutdown()">

🌙 LOCK + SHUT DOWN

</button>


<button
class="logout"
onclick="location.href='/logout'">

LOG OUT

</button>


<div class="footer">

Emergency unlock:
SHIFT + 3

</div>

</div>


<script>

async function sendCommand(url) {

    try {

        const response =
            await fetch(
                url,
                {
                    method: "POST"
                }
            );

        return await response.json();

    } catch {

        return {
            success: false
        };
    }
}


async function lockPC() {

    const result =
        await sendCommand(
            "/lock"
        );

    if (!result.success) {

        alert(
            "Could not lock PC."
        );

        return;
    }

    updateStatus();
}


async function unlockPC() {

    const result =
        await sendCommand(
            "/unlock"
        );

    if (!result.success) {

        alert(
            "Could not unlock PC."
        );

        return;
    }

    updateStatus();
}


async function lockShutdown() {

    if (!confirm(
        "The PC will show the message for 10 seconds and then shut down. Continue?"
    )) {

        return;
    }

    const countdown =
        document.getElementById(
            "countdown"
        );

    const seconds =
        document.getElementById(
            "seconds"
        );

    countdown.style.display =
        "block";

    let remaining = 10;

    seconds.textContent =
        remaining;

    const result =
        await sendCommand(
            "/lock-shutdown"
        );

    if (!result.success) {

        countdown.style.display =
            "none";

        alert(
            "Could not start shutdown."
        );

        return;
    }

    const timer =
        setInterval(
            () => {

                remaining--;

                seconds.textContent =
                    remaining;

                if (remaining <= 0) {

                    clearInterval(
                        timer
                    );

                    const connection =
                        document.getElementById(
                            "connection"
                        );

                    connection.textContent =
                        "● OFFLINE";

                    connection.className =
                        "offline";
                }

            },
            1000
        );
}


async function updateStatus() {

    try {

        const response =
            await fetch(
                "/status"
            );

        if (!response.ok) {
            throw new Error();
        }

        const data =
            await response.json();

        const connection =
            document.getElementById(
                "connection"
            );

        const state =
            document.getElementById(
                "pcstate"
            );

        connection.textContent =
            "● ONLINE";

        connection.className =
            "online";

        if (data.locked) {

            state.textContent =
                "🔒 LOCKED";

            state.className =
                "locked";

        } else {

            state.textContent =
                "🔓 UNLOCKED";

            state.className =
                "unlocked";
        }

    } catch {

        const connection =
            document.getElementById(
                "connection"
            );

        connection.textContent =
            "● OFFLINE";

        connection.className =
            "offline";
    }
}


updateStatus();

setInterval(
    updateStatus,
    3000
);

</script>

</body>

</html>
"""


# ============================================================
# WEB ROUTES
# ============================================================

@app.route("/")
def home():

    if not authenticated():

        return render_template_string(
            LOGIN_HTML
        )

    return render_template_string(
        DASHBOARD_HTML,
        ip=get_local_ip()
    )


@app.route(
    "/login",
    methods=["POST"]
)
def login():

    supplied_pin = request.form.get(
        "pin",
        ""
    )

    if not secrets.compare_digest(
        supplied_pin,
        PIN
    ):

        return (
            "Wrong PIN",
            401
        )

    token = secrets.token_urlsafe(
        32
    )

    logged_in_tokens.add(
        token
    )

    response = redirect("/")

    response.set_cookie(
        "papa_session",
        token,
        httponly=True,
        samesite="Strict"
    )

    return response


@app.route("/logout")
def logout():

    token = request.cookies.get(
        "papa_session"
    )

    if token:

        logged_in_tokens.discard(
            token
        )

    response = redirect("/")

    response.delete_cookie(
        "papa_session"
    )

    return response


@app.route("/status")
def status():

    if not authenticated():

        return jsonify({
            "success": False
        }), 401

    return jsonify({
        "success": True,
        "online": True,
        "locked": is_locked()
    })


@app.route(
    "/lock",
    methods=["POST"]
)
def lock_route():

    if not authenticated():

        return jsonify({
            "success": False
        }), 401

    root.after(
        0,
        lock_pc
    )

    return jsonify({
        "success": True
    })


@app.route(
    "/unlock",
    methods=["POST"]
)
def unlock_route():

    if not authenticated():

        return jsonify({
            "success": False
        }), 401

    root.after(
        0,
        unlock_pc
    )

    return jsonify({
        "success": True
    })


@app.route(
    "/lock-shutdown",
    methods=["POST"]
)
def lock_shutdown():

    if not authenticated():

        return jsonify({
            "success": False
        }), 401

    threading.Thread(
        target=shutdown_after_10_seconds,
        daemon=True
    ).start()

    return jsonify({
        "success": True
    })


# ============================================================
# FLASK SERVER
# ============================================================

def flask_server():

    app.run(
        host="0.0.0.0",
        port=PORT,
        debug=False,
        use_reloader=False,
        threaded=True
    )


# ============================================================
# MAIN
# ============================================================

def main():

    global root

    # Automatically add to Windows Startup.
    install_startup()

    # Hidden Tkinter window.
    root = tk.Tk()
    root.withdraw()

    # Start web server.
    threading.Thread(
        target=flask_server,
        daemon=True
    ).start()

    # Start Shift + 3 emergency hotkey.
    threading.Thread(
        target=emergency_hotkey,
        daemon=True
    ).start()

    print("=" * 60)
    print("PAPA PC REMOTE")
    print("=" * 60)

    print(
        f"Phone address: "
        f"http://{get_local_ip()}:
print("=" * 60)
print("PAPA PC REMOTE")
print("=" * 60)

print(
    f"Phone address: "
    f"http://{get_local_ip()}:{PORT}"
)

print(
    f"PIN: {PIN}"
)

print(
    "PC starts normally."
)

print(
    "Emergency unlock: SHIFT + 3"
)

print(
    "Startup entry installed."
)

print("=" * 60)

root.mainloop()


if __name__ == "__main__":
    main()

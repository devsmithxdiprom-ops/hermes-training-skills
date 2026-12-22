#!/usr/bin/env python3
"""สร้างหรือแก้ภาพผ่าน MaxPlus ใช้ได้ทั้ง Windows และ Mac ไม่ต้องติดตั้งแพ็กเกจเพิ่ม

  make_image.py setup                                     เปิดหน้าต่างให้ใส่ token
  make_image.py check                                     ตรวจ token โดยไม่เสียเครดิต
  make_image.py create --name poster --size 9:16 --prompt-file prompt.txt [--ref เดิม.png]
  make_image.py fetch --job ID --name poster              ดึงภาพที่สร้างค้างไว้ ไม่เสียเครดิต
"""
import argparse, base64, json, os, re, subprocess, sys, time, uuid
import urllib.error, urllib.request

BASE = "https://api.maxplus-ai.cc"
TOKEN_FILE = os.path.join(os.path.expanduser("~"), ".config", "hermes-make-image", "token")
MODELS = ("gpt-image-2.6", "gpt-image-2")  # ราคาเท่ากัน ตัวที่สองใช้เมื่อตัวแรกล้มเหลว
COST = 0.375
SIZES = ("1:1", "4:5", "9:16", "16:9")
POLL_S, WAIT_S = 10, 480


class JobFailed(Exception):
    pass


def die(msg, code=1):
    print(f"ผิดพลาด: {msg}", file=sys.stderr)
    sys.exit(code)


def token():
    try:
        with open(TOKEN_FILE, encoding="utf-8") as f:
            t = f.read().strip()
    except OSError:
        t = ""
    return t or die("ยังไม่ได้ใส่ token ให้รันคำสั่ง setup ก่อน", 3)


def http(method, url, tok, body=None, ctype=None, timeout=180):
    head = {"Authorization": f"Bearer {tok}", "User-Agent": "hermes-make-image/1.0"}
    if ctype:
        head["Content-Type"] = ctype
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=head, method=method), timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except OSError as e:
        die(f"ต่อเซิร์ฟเวอร์ไม่ได้ ({getattr(e, 'reason', e)})")


def explain(status, raw):
    try:
        p = json.loads(raw)
        e = p.get("error")
        msg = e.get("message") if isinstance(e, dict) else e or p.get("message")
    except (ValueError, AttributeError):
        msg = raw[:200].decode("utf-8", "replace")
    hint = {401: "token ไม่ถูกต้องหรือถูกยกเลิก", 402: "เครดิตไม่พอ", 403: "token นี้ไม่มีสิทธิ์สร้างภาพ", 429: "ใช้พร้อมกันมากเกินไป รอสักครู่"}
    return f"{hint.get(status, 'เซิร์ฟเวอร์ไม่รับคำขอ')} (HTTP {status}: {str(msg)[:300]})"


def not_saved(msg):
    # จบด้วยรหัส 0 เพื่อไม่ให้ Agent ลองคำสั่ง python ตัวถัดไปแล้วเปิดหน้าต่างซ้ำ
    print(f"ยังไม่ได้บันทึก token: {msg}")
    sys.exit(0)


def ask():
    """รับ token จากหน้าต่างในเครื่อง คืนค่าว่างเมื่อผู้ใช้ยกเลิก"""
    text = "วาง token ที่ได้รับจากผู้สอน แล้วกด OK"
    if sys.platform == "darwin":
        r = subprocess.run(["osascript", "-e", f'text returned of (display dialog "{text}" default answer "" with hidden answer with title "Hermes make-image")'],
                           capture_output=True, text=True)
        if r.returncode == 0 or "-128" in r.stderr:  # -128 คือกดยกเลิก
            return r.stdout
    else:
        try:
            import tkinter
            from tkinter import simpledialog
            root = tkinter.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            t = simpledialog.askstring("Hermes make-image", text, show="*", parent=root)
            root.destroy()
            return t or ""
        except Exception:  # ไม่มีหน้าจอหรือไม่มี tkinter
            pass
    if not sys.stdin.isatty():
        not_saved("เปิดหน้าต่างไม่ได้ ให้ผู้ใช้เปิด Terminal หรือ PowerShell เอง แล้วรันคำสั่ง setup นี้")
    import getpass
    return getpass.getpass("วาง token แล้วกด Enter (จะไม่เห็นตัวอักษร): ")


def setup():
    t = ask()
    t = re.sub(r"\s+", "", t)  # เผื่อคัดลอกมาแล้วมีช่องว่างหรือขึ้นบรรทัดใหม่
    if not t:
        not_saved("ผู้ใช้ปิดหน้าต่างหรือไม่ได้ใส่ token")
    if not re.fullmatch(r"[\x21-\x7e]{16,}", t):
        not_saved(f"รูปแบบไม่ถูกต้อง ได้รับ {len(t)} ตัวอักษร token ปกติขึ้นต้นด้วย ccsk- ให้คัดลอกใหม่ให้ครบ")
    status, raw = http("GET", f"{BASE}/v1/me", t, timeout=30)
    if status >= 400:
        not_saved(explain(status, raw))
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    with os.fdopen(os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(t)
    print("บันทึก token ในเครื่องนี้แล้ว ใช้งานได้")


def check():
    status, raw = http("GET", f"{BASE}/v1/me", token(), timeout=30)
    if status >= 400:
        die(explain(status, raw))
    print("token ใช้ได้")


def multipart(fields, path):
    b = uuid.uuid4().hex
    ext = path.lower().rsplit(".", 1)[-1]
    mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}.get(ext, "image/png")
    out = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
    with open(path, "rb") as f:
        out += f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="ref.{ext}"\r\nContent-Type: {mime}\r\n\r\n'.encode() + f.read()
    return out + f"\r\n--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"


def wait(tok, job):
    end = time.time() + WAIT_S
    while True:
        status, raw = http("GET", f"{BASE}/v1/images/{job}", tok, timeout=60)
        if status >= 400:
            die(explain(status, raw))
        p = json.loads(raw)
        if p.get("status") == "completed":
            return p
        if p.get("status") not in ("queued", "processing", "pending"):
            raise JobFailed((p.get("error") or {}).get("message") or p.get("status"))
        if time.time() > end:
            die(f"ภาพยังไม่เสร็จ ดึงภายหลังได้โดยไม่เสียเครดิตด้วย fetch --job {job}")
        time.sleep(POLL_S)


def submit(tok, model, prompt, size, ref):
    fields = {"model": model, "prompt": prompt, "size": size, "n": 1}
    if ref:
        status, raw = http("POST", f"{BASE}/v1/images/edits", tok, *multipart(fields, ref))
    else:
        status, raw = http("POST", f"{BASE}/v1/images/generations", tok, json.dumps({**fields, "async": True}).encode(), "application/json")
    if status == 503:
        raise JobFailed(explain(status, raw))
    if status >= 400:
        die(explain(status, raw))
    p = json.loads(raw)
    if p.get("id") and p.get("status") not in (None, "completed"):
        print(f"รับงานแล้ว job {p['id']}", flush=True)
        p = wait(tok, p["id"])
    return p


def image_bytes(tok, p):
    item = (p.get("data") or [{}])[0]
    if item.get("b64_json"):
        return base64.b64decode(item["b64_json"])
    url = item.get("url") or f"/v1/images/{p.get('id')}/content?index=0"
    if url.startswith("data:"):
        return base64.b64decode(url.split(",", 1)[1])
    if not url.startswith("http"):
        url = BASE + url
    # ส่ง token เฉพาะเซิร์ฟเวอร์ของ MaxPlus
    if url.startswith(BASE + "/"):
        status, raw = http("GET", url, tok)
    else:
        with urllib.request.urlopen(url, timeout=180) as r:
            status, raw = r.status, r.read()
    return raw if status < 400 else die(explain(status, raw))


def target(name):
    home = os.path.expanduser("~")
    desk = next((d for d in (os.path.join(home, "OneDrive", "Desktop"), os.path.join(home, "Desktop")) if os.path.isdir(d)), home)
    folder = os.path.join(desk, "AI-Images")
    os.makedirs(folder, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-") or "image"
    path, i = os.path.join(folder, stem + ".png"), 2
    while os.path.exists(path):
        path, i = os.path.join(folder, f"{stem}-{i}.png"), i + 1
    return path


def preview(path):
    small = path[:-4] + ".preview.png"
    q = lambda s: "'" + s.replace("'", "''") + "'"
    ps = ("Add-Type -AssemblyName System.Drawing; $i=[Drawing.Image]::FromFile(" + q(path) + ");"
          "$r=512/[Math]::Max($i.Width,$i.Height); $b=New-Object Drawing.Bitmap $i,([int]($i.Width*$r)),([int]($i.Height*$r));"
          "$b.Save(" + q(small) + ",[Drawing.Imaging.ImageFormat]::Png)")
    cmd = ["powershell", "-NoProfile", "-Command", ps] if os.name == "nt" else ["sips", "-s", "format", "png", "-Z", "512", path, "--out", small]
    try:
        subprocess.run(cmd, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        pass
    return small if os.path.isfile(small) else None


def save(tok, p, name, show):
    data = image_bytes(tok, p)
    if len(data) < 1000 or data[:1] in (b"{", b"<"):
        die("ไฟล์ที่ได้ไม่ใช่ภาพ")
    path = target(name)
    with open(path, "wb") as f:
        f.write(data)
    print(f"ภาพ: {path}")
    print(f"ภาพย่อสำหรับตรวจ: {preview(path) or 'สร้างไม่ได้ ให้ผู้ใช้เปิดภาพตรวจเอง'}")
    if show:
        try:
            os.startfile(path) if os.name == "nt" else subprocess.run(["open", path], capture_output=True)
        except OSError:
            pass


def create(a):
    tok = token()
    try:
        with open(os.path.expanduser(a.prompt_file), encoding="utf-8-sig") as f:
            prompt = f.read().strip()
    except (OSError, UnicodeDecodeError) as e:
        die(f"อ่านไฟล์คำสั่งภาพไม่ได้ ({e})", 2)
    if not prompt:
        die("ไฟล์คำสั่งภาพว่างอยู่", 2)
    ref = os.path.expanduser(a.ref) if a.ref else None
    if ref and not os.path.isfile(ref):
        die(f"ไม่พบภาพต้นฉบับ {ref}", 2)
    t0 = time.time()
    for i, model in enumerate(MODELS):
        try:
            p = submit(tok, model, prompt, a.size, ref)
            break
        except JobFailed as e:
            print(f"{model} สร้างไม่สำเร็จ ({e}) งานที่ล้มเหลวได้เครดิตคืน", file=sys.stderr)
            if i + 1 == len(MODELS):
                die("สร้างภาพไม่สำเร็จ ลองใหม่ภายหลัง")
    save(tok, p, a.name, not a.no_open)
    print(f"โมเดล {model} · {time.time() - t0:.0f} วินาที · {COST} เครดิต")


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup")
    sub.add_parser("check")
    c = sub.add_parser("create")
    c.add_argument("--prompt-file", required=True)
    c.add_argument("--size", choices=SIZES, default="1:1")
    c.add_argument("--ref")
    f = sub.add_parser("fetch")
    f.add_argument("--job", required=True)
    for x in (c, f):
        x.add_argument("--name", required=True)
        x.add_argument("--no-open", action="store_true")
    a = ap.parse_args()
    if a.cmd == "setup":
        setup()
    elif a.cmd == "check":
        check()
    elif a.cmd == "create":
        create(a)
    else:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", a.job):
            die("เลข job ไม่ถูกต้อง", 2)
        tok = token()
        try:
            save(tok, wait(tok, a.job), a.name, not a.no_open)
        except JobFailed as e:
            die(f"งานนี้ล้มเหลว ({e})")


if __name__ == "__main__":
    main()

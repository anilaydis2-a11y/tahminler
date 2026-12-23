"""Python 3.12. Run from any folder with the target repo as argument."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n",b"\n")).hexdigest()


def install():
    parser = argparse.ArgumentParser(description="RC9 yön, beraberlik ve İY/MS kurulumu")
    parser.add_argument("repo",type=Path)
    parser.add_argument("--kontrol",action="store_true")
    args = parser.parse_args()
    root = args.repo.resolve(strict=True)
    package = Path(__file__).resolve().parent
    manifest = json.loads((package/"manifest.json").read_text(encoding="utf8"))
    if not all((root/x).is_file() for x in ("rc8_daily.py","production401.py","package4_archive/protocol.json")):
        raise SystemExit("Hedef dizinde gerekli RC8 dosyaları bulunamadı.")
    for name,h in json.loads((package/"uyumluluk.json").read_text(encoding="utf8")).items():
        if not (root/name).is_file() or digest((root/name).read_bytes())!=h:
            raise SystemExit("RC8 bileşeni uyumsuz. Dosyalar korunuyor. "+name)
    changes = {}
    for name,entry in manifest.items():
        path = root/name
        if (not path.resolve().is_relative_to(root) or path.is_symlink()
                or not path.parent.is_dir() or Path(name).is_absolute() or ".." in Path(name).parts):
            raise SystemExit("Geçersiz yol "+name)
        new = (package/"dosyalar"/name).read_bytes()
        old = path.read_bytes() if path.exists() else None
        if digest(new)!=entry["rc9"]:
            raise SystemExit("Paket bütünlüğü hatası "+name)
        current = digest(old) if old is not None else None
        if current==entry["rc9"]:
            continue
        if current!=entry["rc8"]:
            raise SystemExit("Yerel değişiklik veya farklı sürüm bulundu. Dosyalar korunuyor. "+name)
        changes[name] = old,new
    if not changes:
        print("RC9 zaten kurulu.")
        return
    print("Uyumlu dosyalar",*changes,sep="\n")
    if args.kontrol:
        return
    with tempfile.NamedTemporaryFile(dir=root.parent,prefix="rc9-yedek-",suffix=".zip",delete=False) as f:
        with zipfile.ZipFile(f,"w",zipfile.ZIP_DEFLATED) as z:
            for name,(old,new) in changes.items():
                if old is not None:
                    z.writestr(name,old)
            z.writestr("yeni-dosyalar.txt","\n".join(k for k,v in changes.items() if v[0] is None))
    print("Yedek",f.name)
    written = []
    try:
        for name,(old,new) in changes.items():
            path = root/name
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as t:
                t.write(new)
            Path(t.name).replace(path)
            written.append(name)
    except BaseException:
        for name in reversed(written):
            old = changes[name][0]
            if old is None:
                (root/name).unlink()
            else:
                (root/name).write_bytes(old)
        raise
    print("RC9 dosyaları yerleştirildi. GitHub'a gönderim yapılmadı.")


if __name__=="__main__":
    install()

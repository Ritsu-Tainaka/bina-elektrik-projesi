#!/usr/bin/env bash
# girdiler/ içindeki bütün binaları baştan sona üretir ve denetler (4'ü aynı anda).
# Kullanım: testler/hepsi.sh [--sadece-denetim]     Çıktılar: cikti/testler/<bina>/
K=$(cd "$(dirname "$0")/.." && pwd); O=$K/cikti/testler; mkdir -p "$O"; rm -f "$O"/*.sonuc
export K O PYTHONDONTWRITEBYTECODE=1
# j_piksel testi bir kroki resmi ister; depoda resim tutulmaz, oda koordinatlarından çizilir
python3 - "$K/testler/girdiler" <<'PY' || exit 1
import json, pathlib, sys
from PIL import Image, ImageDraw
d = pathlib.Path(sys.argv[1]); r = Image.new("RGB", (1100, 1000), "white"); c = ImageDraw.Draw(r)
for s in json.loads((d / "j_piksel.json").read_text(encoding="utf-8"))["kroki_sablonlari"].values():
    for o in s["odalar"]:
        x0, y0, x1, y1 = o["kutu"]; c.rectangle([min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)], outline="black", width=3)
r.save(d / "kroki.png")
PY
bir() {
  n=$(basename "$1" .json); s=$K/bina-elektrik-projesi/scripts; o=$O/$n; g=$1; shift; mkdir -p "$o"
  { python3 "$s/kroki_olcek.py" dogrula "$g" "$o/olculu.json" "$o/dogrulama" &&
    python3 "$s/bina_hesap_yerlesim.py" "$o/olculu.json" "$o/plan.json" "$o/rapor.md" &&
    python3 "$s/dxf_uret.py" "$o/plan.json" "$o/proje.dxf" &&
    python3 "$s/kontrol_onizle.py" "$o/proje.dxf" "$o/plan.json" "$o/onizleme" --pdf "$o/proje.pdf" "$@"; } > "$o/log.txt" 2>&1
  k=$?; { echo "[$n] çıkış=$k"; grep -E "DENETİM|KALDI|HATA|Error" "$o/log.txt"; } > "$O/$n.sonuc"; return $k
}
export -f bir
ls "$K"/testler/girdiler/*.json | xargs -P 4 -I{} bash -c 'bir "$@"' _ {} "$@"; k=$?
cat "$O"/*.sonuc; exit $k

#!/usr/bin/env python3
"""Ganze-Person-Wache auf RTMPose (Betreiber-Go 03.08. abends: "baue die wache
mit der rtmpose").

Reines onnxruntime + numpy + cv2 — KEIN mmpose/mmcv/rtmlib im Produktpfad.
Pipeline exakt nach Primaerquellen nachgebaut (rtmlib-Quellcode + pipeline.json
des ONNX-SDK-Pakets, Opus-Recherche 03.08.): padding 1.25, top-down affine auf
192x256, BGR->RGB (pipeline.json "to_rgb": true — rtmlib selbst laesst das weg,
das Modellpaket ist hier die Wahrheit), Normalisierung mean/std, NCHW float32;
SimCC-Decode argmax/2.0, Score = Mittel der beiden Achsen-Maxima (roh, nicht
0..1-garantiert; brauchbarer Arbeitsbereich laut Messung 0.43-0.5).

Modell: rtmpose-m Halpe-26 (Apache-2.0, prototyp/modelle/rtmpose/ — 146 MB,
bewusst NICHT im Git; Bezug gepinnt:
https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/rtmpose-m_simcc-body7_pt-body7-halpe26_700e-256x192-4d3e73dd_20230605.zip
https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/rtmpose-s_simcc-body7_pt-body7-halpe26_700e-256x192-7f134165_20230605.zip
). Halpe-26 liefert neben COCO-17 auch Kopfmitte (17) und Fusspunkte (20-25)
— genau die Punkte, die die Wache braucht.

WACHE-REGELN je Crop (bbox = ganzer Crop):
  kopf     = max Score aus {nase, augen, ohren, kopfmitte}
  knoechel = min(links, rechts)
  fuesse   = min(links, rechts) je max{grosszeh, kleinzeh, ferse}
  komplett = alle drei >= Schwelle UND kein Pflichtpunkt im Randstreifen
EHRLICHE GRENZE: top-down sieht nur die Hauptperson — eine ZWEITE Person im
Bild (<Name>/K19-Klasse) kann diese Wache nicht erkennen; dafuer ist RTMO
(One-Stage-Zaehler) der naechste Baustein.

Kommandos:
  benchmark [SCHWELLE]  am 68er-Pruefset messen (Sweep, Konfusion, Fehlerliste)
  bild <pfad> [SCHWELLE]  Einzelbild pruefen (Debug)

Aufruf: ./venv/bin/python prototyp/pose_wache.py benchmark
"""
import collections
import glob
import json
import os
import sys
import time

import cv2
import numpy as np
import onnxruntime as ort

HIER = os.path.dirname(os.path.abspath(__file__))
MODELL_STD = glob.glob(os.path.join(
    HIER, "modelle", "rtmpose", "**", "rtmpose-m_*", "end2end.onnx"),
    recursive=True)
MEAN = np.array([123.675, 116.28, 103.53], dtype=np.float32)
STD = np.array([58.395, 57.12, 57.375], dtype=np.float32)
INPUT_SIZE = (192, 256)          # (w, h) laut pipeline.json
SPLIT_RATIO = 2.0
SCHWELLE_STD = 0.60              # geeicht am 68er-Pruefset (Regel B, 62/68; s. Benchmark)
RAND_PX = 3                      # Pflichtpunkt naeher als das am Rand = abgeschnitten

KOPF_IDX = [0, 1, 2, 3, 4, 17]           # nase, augen, ohren, kopfmitte
KNOECHEL = (15, 16)
FUSS_L, FUSS_R = [20, 22, 24], [21, 23, 25]


def _get_3rd_point(a, b):
    d = a - b
    return b + np.r_[-d[1], d[0]]


def warp_matrix(center, scale, ausgabe):
    dst_w, dst_h = ausgabe
    src = np.zeros((3, 2), dtype=np.float32)
    src[0] = center
    src[1] = center + np.array([0., scale[0] * -0.5])
    src[2] = _get_3rd_point(src[0], src[1])
    dst = np.zeros((3, 2), dtype=np.float32)
    dst[0] = [dst_w * 0.5, dst_h * 0.5]
    dst[1] = dst[0] + np.array([0., dst_w * -0.5])
    dst[2] = _get_3rd_point(dst[0], dst[1])
    return cv2.getAffineTransform(src, dst)


class PoseWache:
    def __init__(self, modell=None, schwelle=SCHWELLE_STD):
        modell = modell or (MODELL_STD[0] if MODELL_STD else None)
        if not modell or not os.path.exists(modell):
            raise RuntimeError("RTMPose-ONNX fehlt (prototyp/modelle/rtmpose/)")
        # Thread-Kappung aus der zentralen Quelle (#21-Nachzug 11.08.): ohne SessionOptions
        # baut ORT den Pool nach hardware_concurrency des WIRTS — im Dienstprozess
        # (core/personlive) lief RTMPose als letzte ungekappte Session. Fail-open:
        # die Kappung ist Optimierung, ihr Fehlschlag darf die Wache nie kosten.
        so = None
        try:
            from face_audit import _ort_thread_opts
            so = _ort_thread_opts()
        except Exception:
            pass
        self.sess = ort.InferenceSession(modell, providers=["CPUExecutionProvider"],
                                         sess_options=so)
        self.schwelle = schwelle

    def skelett(self, bild_bgr, bbox=None):
        """Keypoints (26,2) in Bildkoordinaten + Scores (26,)."""
        H, W = bild_bgr.shape[:2]
        x1, y1, x2, y2 = bbox or (0, 0, W, H)
        center = np.array([(x1 + x2) / 2, (y1 + y2) / 2], dtype=np.float32)
        scale = np.array([(x2 - x1) * 1.25, (y2 - y1) * 1.25], dtype=np.float32)
        w, h = INPUT_SIZE
        if scale[0] > scale[1] * (w / h):
            scale = np.array([scale[0], scale[0] / (w / h)], dtype=np.float32)
        else:
            scale = np.array([scale[1] * (w / h), scale[1]], dtype=np.float32)
        m = warp_matrix(center, scale, INPUT_SIZE)
        warp = cv2.warpAffine(bild_bgr, m, INPUT_SIZE, flags=cv2.INTER_LINEAR)
        x = warp.astype(np.float32)[:, :, ::-1]          # BGR -> RGB (pipeline.json)
        x = (x - MEAN) / STD
        blob = np.ascontiguousarray(x.transpose(2, 0, 1)[None], dtype=np.float32)
        sx, sy = self.sess.run(["simcc_x", "simcc_y"], {"input": blob})
        k = sx.shape[1]
        xl = np.argmax(sx.reshape(k, -1), axis=1)
        yl = np.argmax(sy.reshape(k, -1), axis=1)
        scores = 0.5 * (np.amax(sx.reshape(k, -1), axis=1)
                        + np.amax(sy.reshape(k, -1), axis=1))
        pts = np.stack((xl, yl), axis=-1).astype(np.float32) / SPLIT_RATIO
        pts = pts / np.array(INPUT_SIZE, dtype=np.float32) * scale
        pts = pts + center - scale / 2
        return pts, scores

    def pruefen(self, bild_bgr):
        """(komplett, detail) — die Wache-Regeln."""
        H, W = bild_bgr.shape[:2]
        pts, sc = self.skelett(bild_bgr)
        t = self.schwelle
        kopf = float(max(sc[i] for i in KOPF_IDX))
        kn_l, kn_r = float(sc[KNOECHEL[0]]), float(sc[KNOECHEL[1]])
        # Regel B (Benchmark-Sieger): Grosszeh UND Ferse muessen je Seite
        # tragen — das max ueber alle Fusspunkte liess verdeckte Fuesse durch
        fu_l = float(min(sc[20], sc[24]))
        fu_r = float(min(sc[21], sc[25]))
        gruende = []
        if kopf < t:
            gruende.append(f"kopf {kopf:.2f}")
        if min(kn_l, kn_r) < t:
            gruende.append(f"knoechel {kn_l:.2f}/{kn_r:.2f}")
        if min(fu_l, fu_r) < t:
            gruende.append(f"fuesse {fu_l:.2f}/{fu_r:.2f}")
        # Rand-Check nur fuer Punkte, die als sichtbar gelten; Rand relativ zur
        # Crop-Groesse (fester Pixelwert war bei 300-600px-Crops wirkungslos)
        rand = max(RAND_PX, int(0.015 * H))
        for name, idxs in (("kopf", KOPF_IDX), ("fuss", FUSS_L + FUSS_R + list(KNOECHEL))):
            for i in idxs:
                if sc[i] >= t:
                    px, py = pts[i]
                    if px < rand or px > W - rand or py < rand or py > H - rand:
                        gruende.append(f"{name}-punkt am Rand")
                        break
            else:
                continue
            break
        detail = {"kopf": round(kopf, 3), "knoechel": [round(kn_l, 3), round(kn_r, 3)],
                  "fuesse": [round(fu_l, 3), round(fu_r, 3)],
                  "gruende": gruende,
                  "scores": [round(float(s), 3) for s in sc],
                  "punkte": [[round(float(x), 1), round(float(y), 1)] for x, y in pts]}
        return (not gruende), detail


def benchmark(schwelle=None):
    # EINGEFRORENES Pruefset (03.08., 41 tauglich/27 raus, Opus+Betreiber-bestaetigt)
    # — referenz_kandidaten/ wird von jeder Neu-Ernte ueberschrieben, das
    # Pruefset nicht. Neue Regel-/Modell-Staende IMMER hieran messen.
    PS = os.path.join(os.environ.get("SUSLIK_WERKSTATT") or os.path.join(HIER, "daten"), "pruefset_ganzeperson")
    soll = {}
    for l in open(os.path.join(PS, "soll_urteile.jsonl")):
        if l.strip():
            u = json.loads(l)
            soll[(u["person"], u["nr"])] = u
    faelle = []
    for l in open(os.path.join(PS, "manifest.jsonl")):
        if not l.strip():
            continue
        k = json.loads(l)
        s = soll.get((k["person"], k["nr"]))
        if s:
            faelle.append((f"{k['person']}/{k['nr']}", s["ok"], s.get("problem", ""),
                           os.path.join(PS, "bilder", k["person"], k["datei"])))
    wache = PoseWache()
    # einmal Skelette rechnen, dann Schwellen-Sweep auf den Scores
    mess = []
    t0 = time.time()
    for kid, s_ok, s_grund, pfad in faelle:
        im = cv2.imread(pfad)
        wache.schwelle = 0  # pruefen() nur fuer Skelett+Detail, Urteil kommt im Sweep
        _, det = wache.pruefen(im)
        mess.append((kid, s_ok, s_grund, det, im.shape[1::-1]))
    dauer = (time.time() - t0) / len(faelle)
    print(f"{len(faelle)} Crops, {dauer*1000:.0f} ms je Crop (CPU, inkl. I/O)\n")

    def urteil(det, t):
        noetig = [det["kopf"], min(det["knoechel"]), min(det["fuesse"])]
        rand = any("Rand" in g for g in det["gruende"])
        return all(v >= t for v in noetig) and not rand

    print("Schwelle | richtig | faelschlich_raus | DURCHGERUTSCHT")
    beste = None
    for t in [0.30, 0.35, 0.40, 0.43, 0.45, 0.50, 0.55, 0.60]:
        kf = collections.Counter()
        for kid, s_ok, _, det, _ in mess:
            kf[(s_ok, urteil(det, t))] += 1
        richtig = kf[(True, True)] + kf[(False, False)]
        zeile = (t, richtig, kf[(True, False)], kf[(False, True)])
        print("  %.2f   |  %2d/68  |       %2d         |      %2d" % zeile)
        if beste is None or (zeile[3], -zeile[1]) < (beste[3], -beste[1]):
            beste = zeile
    t = beste[0]
    print(f"\nBeste Schwelle {t} -> Fehlerliste:")
    aus = []
    for kid, s_ok, s_grund, det, groesse in mess:
        w = urteil(det, t)
        aus.append({"id": kid, "soll": s_ok, "wache": w, "detail": det})
        if w != s_ok:
            art = "DURCHGERUTSCHT" if not s_ok else "faelschlich raus"
            print(f"  {art:16} {kid:16} soll: {s_grund[:45] or 'tauglich'}")
            print(f"                   Scores kopf {det['kopf']} kn {det['knoechel']} "
                  f"fuss {det['fuesse']} {det['gruende']}")
    ziel = os.path.join(os.environ.get("SUSLIK_WERKSTATT") or os.path.join(HIER, "daten"), "pose_wache_urteile.json")
    json.dump({"schwelle": t, "ms_je_crop": round(dauer * 1000),
               "urteile": aus}, open(ziel, "w"), indent=1, ensure_ascii=False)
    print(f"\nErgebnis: {ziel}")


if __name__ == "__main__":
    kmd = sys.argv[1] if len(sys.argv) > 1 else "benchmark"
    if kmd == "benchmark":
        benchmark()
    elif kmd == "bild":
        w = PoseWache(schwelle=float(sys.argv[3]) if len(sys.argv) > 3 else SCHWELLE_STD)
        ok, det = w.pruefen(cv2.imread(sys.argv[2]))
        print("komplett" if ok else "NICHT komplett", json.dumps(det, indent=1))
    else:
        sys.exit(f"unbekanntes Kommando: {kmd}")

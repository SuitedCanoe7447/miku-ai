# -*- coding: utf-8 -*-
"""LE CAPTEUR CAMÉRA de MIKU-01 — ses yeux (sur le Raspberry Pi).

À lancer sur le Pi, à côté du cerveau (le LLM) :

  python3 -m miku.capteurs.camera --post 7310
  python3 -m miku.capteurs.camera --post 7310 --cerveau-vision moondream

Il regarde, détecte les visages (OpenCV, Haar — léger, le Pi suit sans
problème) et le mouvement (différence d'images), et raconte TOUT ça au
post MIKU-LINK en messages `vue`. C'est l'organe Vue (miku/mind/vue.py)
qui décide ce que ça lui fait — le capteur, lui, ne fait que raconter.

Option --cerveau-vision : si ton NPU + Ollama font tourner un petit
modèle VISION (ex. moondream, llava), le capteur lui demande de temps en
temps « qu'est-ce que tu vois ? » et la description part avec le
rapport — elle « pense » alors ce qu'elle voit avec les mots du modèle.

Dépendance (côté CAPTEUR seulement, jamais dans le cerveau) :
  pip install opencv-python-headless --break-system-packages
"""
import argparse
import base64
import json
import socket
import time
import urllib.request

POST_DÉFAUT = 7310
FPS = 2.0                    # rapports par seconde (largement assez)
ECHELLE_MOUVEMENT = 0.25     # l'image réduite pour le diff de mouvement
SEUIL_PIXEL = 25             # écart de gris qui compte comme « changé »
LARGEUR_VISAGE_MÈTRES = 0.16  # un visage humain fait ~16 cm de large
FOCALE = 420.0               # px, à calibrer sur TA caméra (distance = f*16cm/largeur_px)
DÉLAI_CERVEAU = 8.0          # secondes entre deux questions au cerveau-vision
LARGEUR_CERVEAU = 384        # l'image réduite pour le modèle vision


def _visages(cadre_gris, cascade):
    """Les visages détectés -> [{angle, distance}] (angle -1..1)."""
    détections = cascade.detectMultiScale(cadre_gris, 1.2, 5,
                                          minSize=(60, 60))
    largeur = cadre_gris.shape[1]
    visages = []
    for (x, y, l, h) in détections:
        centre = (x + l / 2) / max(largeur, 1)     # 0..1
        angle = (centre - 0.5) * 2.0               # -1 (gauche)..1 (droite)
        distance = (FOCALE * LARGEUR_VISAGE_MÈTRES / max(l, 1))
        visages.append({"angle": round(angle, 2),
                        "distance": round(distance, 2)})
    return visages


def _mouvement(précédent, cadre_gris):
    """La part de l'image qui a changé depuis la frame d'avant (0..1)."""
    if précédent is None:
        return 0.0
    diff = (cadre_gris.astype("int16") - précédent.astype("int16"))
    bougé = (abs(diff) > SEUIL_PIXEL).mean()
    return float(bougé)


def _demande_au_cerveau(jpeg, modèle, hôte):
    """Le cerveau-vision (NPU + Ollama) : qu'est-ce que tu vois ?"""
    image = base64.b64encode(jpeg).decode()
    corps = json.dumps({"model": modèle, "stream": False, "options":
                        {"num_predict": 40, "temperature": 0.4},
                        "messages": [{"role": "user", "content":
                                      "Décris en UNE phrase courte, en "
                                      "français, ce que tu vois.",
                                      "images": [image]}]}).encode()
    r = urllib.request.Request(
        f"http://{hôte}/api/chat", data=corps,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=30) as resp:
        return json.loads(resp.read().decode()) \
            .get("message", {}).get("content", "")


def main():
    ap = argparse.ArgumentParser(
        description="Les yeux de MIKU-01 (capteur caméra -> post MIKU-LINK)")
    ap.add_argument("--host", default="127.0.0.1",
                    help="l'adresse du post MIKU-LINK")
    ap.add_argument("--post", type=int, default=POST_DÉFAUT)
    ap.add_argument("--caméra", type=int, default=0,
                    help="l'index de la caméra (0 = celle du Pi)")
    ap.add_argument("--cerveau-vision", default="", metavar="MODÈLE",
                    help="un modèle VISION d'Ollama (ex. moondream) : il "
                         "raconte ce qu'elle voit avec ses mots (NPU !)")
    ap.add_argument("--ollama", default="127.0.0.1:11434")
    a = ap.parse_args()

    try:
        import cv2
        import numpy as np
    except ImportError:
        print("Il manque la caméra-côté capteur (le cerveau, lui, n'en a\n"
              "JAMAIS besoin) :\n"
              "  pip install opencv-python-headless --break-system-packages")
        return

    cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    if cascade.empty():
        print("cascade Haar introuvable — la vue ne verra que le mouvement")
        cascade = None

    cam = cv2.VideoCapture(a.caméra)
    if not cam.isOpened():
        print(f"caméra {a.caméra} introuvable — vérifie le branchement")
        return
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    sock = socket.create_connection((a.host, a.post), timeout=5)

    def raconte(**champs):
        champs["type"] = "vue"
        champs["de"] = "CAMERA"
        try:
            sock.sendall((json.dumps(champs, ensure_ascii=False) + "\n")
                         .encode("utf-8"))
        except OSError:
            pass

    print(f"les yeux de MIKU sont ouverts : caméra {a.caméra} -> "
          f"post {a.host}:{a.post}"
          + (f" + cerveau-vision {a.cerveau_vision}" if a.cerveau_vision
             else ""))
    précédent = None
    dernier_cerveau = 0.0
    période = 1.0 / FPS
    while True:
        t0 = time.time()
        ok, cadre = cam.read()
        if not ok:
            time.sleep(0.2)
            continue
        gris = cv2.cvtColor(cadre, cv2.COLOR_BGR2GRAY)
        petit = cv2.resize(gris, None, fx=ECHELLE_MOUVEMENT,
                           fy=ECHELLE_MOUVEMENT)
        rapport = {"visages": _visages(gris, cascade) if cascade is not None
                   else [],
                   "mouvement": round(_mouvement(précédent, petit), 3)}
        précédent = petit
        if a.cerveau_vision and time.time() - dernier_cerveau >= DÉLAI_CERVEAU:
            dernier_cerveau = time.time()
            try:
                jpeg_petit = cv2.imencode(
                    ".jpg", cv2.resize(cadre, (LARGEUR_CERVEAU,
                                               int(LARGEUR_CERVEAU * 3 / 4))),
                    [cv2.IMWRITE_JPEG_QUALITY, 60])[1].tobytes()
                phrase = _demande_au_cerveau(jpeg_petit, a.cerveau_vision,
                                             a.ollama)
                if phrase:
                    rapport["description"] = " ".join(phrase.split())[:200]
            except (OSError, ValueError, KeyError):
                pass                   # cerveau absent : elle voit quand même
        raconte(**rapport)
        time.sleep(max(0.0, période - (time.time() - t0)))


if __name__ == "__main__":
    main()

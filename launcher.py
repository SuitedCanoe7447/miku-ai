#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MIKU-01 lanceur — tout le projet dans un menu, en 2 touches.

    python3 launcher.py

  1) Lancer MIKU-01      : viewer web + post social (+ cortex si dispo)
  2) Faire entrer un ami : un agent ami (bot) qui rejoint la pièce
  3) Démo de vie sociale : Miku + 3 amis qui discutent seuls (sans Unity)
  4) Démo fast food      : elle gère des missions dans un monde 3D factice
  5) Régénérer l'avatar  : FBX -> GLB from scratch
  6) Lancer les tests

Le menu demande les options une par une : Entrée suffit pour le défaut.
Ctrl+C pour arrêter proprement.
"""

import subprocess
import sys
import time

PORT_POST = 7310
PORT_WEB = 8080


def demander(question, defaut):
    try:
        reponse = input(f"{question} [{defaut}] : ").strip()
    except EOFError:
        reponse = ""
    return reponse or defaut


def lancer_miku():
    terrain = demander("Terrain (flat/mix/slope/stairs/bumpy)", "mix")
    nom = demander("Son nom (choisit son persona)", "MIKU-01")
    cortex = demander("Cortex (Ollama) : oui/non", "oui")
    cmd = [sys.executable, "-m", "miku.avatar.serve2",
           "--terrain", terrain, "--nom", nom, "--post", str(PORT_POST)]
    if cortex.lower().startswith("o"):
        cmd.append("--cortex")
    print("\n→ " + " ".join(cmd) + "\n")
    print(f"Viewer : http://127.0.0.1:{PORT_WEB}/viewer   "
          f"Sa vie sociale : http://127.0.0.1:{PORT_WEB}/social")
    try:
        subprocess.run(cmd)
    except KeyboardInterrupt:
        pass


def _lier_amis(noms, port, bavard=20.0):
    from miku.social.ami import AmiAgent
    amis = []
    for n in noms:
        try:
            amis.append(AmiAgent(n, port=port, bavard=bavard,
                                 verbose=True))
        except OSError as e:
            print(f"✗ {n} n'arrive pas à rejoindre le post ({e})")
    return amis


def entrer_un_ami():
    port = int(demander("Port du post MIKU-LINK", str(PORT_POST)))
    nom = demander("Nom de l'ami", "NOVA-02")
    print(f"\n{nom} entre dans la pièce (Ctrl+C pour le faire partir)...\n")
    from miku.social.ami import AmiAgent
    try:
        ami = AmiAgent(nom, port=port)
    except OSError as e:
        print(f"✗ Impossible de joindre le post {port} : {e}")
        print("  (lance d'abord l'option 1 — Miku ouvre le post)")
        return
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        ami.stop()


def demo_vie_sociale():
    """Tout dans un terminal : le post, Miku (viewer), et 3 amis qui
    discutent, s'endorment, se charrient. L'option la plus drôle."""
    print("\nDÉMO — Miku + 3 amis, sans Unity ni rien installer.\n")
    serveur = subprocess.Popen([sys.executable, "-m", "miku.avatar.serve2",
                                "--terrain", "mix", "--post", str(PORT_POST)])
    time.sleep(2.0)                      # le temps que le post ouvre
    amis = _lier_amis(["NOVA-02", "CHARA-02", "LOMI-02"], PORT_POST,
                      bavard=18.0)
    print(f"\nRegarde : http://127.0.0.1:{PORT_WEB}/social   (Ctrl+C = fin)\n")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for a in amis:
            a.stop()
        serveur.terminate()


def demo_fastfood():
    """Le monde 3D, sans Unity : un « Unity de poche » (demo_monde) qui
    diffuse la salle (sol, objets, amis), Miku enchaîne les missions :
    aller chercher la barquette de frites, la porter au client... Son
    corps marche POUR DE VRAI vers les objectifs (pilote de marche)."""
    print("\nDÉMO FAST FOOD — missions + marche réelle, sans Unity.\n")
    nom = demander("Son nom", "MIKU-01")
    amis_noms = [x.strip() for x in demander(
        "Amis présents", "NOVA-02,CHARA-02").split(",") if x.strip()]
    serveur = subprocess.Popen([sys.executable, "-m", "miku.avatar.serve2",
                                "--terrain", "flat", "--nom", nom,
                                "--post", str(PORT_POST), "--mission"])
    time.sleep(2.0)                      # le temps que le post ouvre
    monde = None
    amis = []
    try:
        from miku.demo_monde import MondeFaux
        monde = MondeFaux(port=PORT_POST, miku_nom=nom, amis=amis_noms)
        amis = _lier_amis(amis_noms, PORT_POST, bavard=25.0)
    except OSError as e:
        print(f"✗ Le monde n'arrive pas à se brancher : {e}")
    print(f"\nSa mission : http://127.0.0.1:{PORT_WEB}/mission")
    print(f"Sa tête     : http://127.0.0.1:{PORT_WEB}/social")
    print(f"Son corps   : http://127.0.0.1:{PORT_WEB}/viewer   (Ctrl+C = fin)\n")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for a in amis:
            a.stop()
        if monde:
            monde.stop()
        serveur.terminate()


def regenerer_avatar():
    cmd = (f"{sys.executable} -c \"from miku.avatar.fbx import FBXScene; "
           "from miku.avatar.gltf_builder import build_glb; "
           "sc = FBXScene('model_raw/extract/source/hatsune mega mix.fbx'); "
           "build_glb(sc, 'model_raw/miku_megamix.glb', "
           "height_target=1.60)\"")
    try:
        subprocess.run(cmd, shell=True, check=True)
        print("✓ model_raw/miku_megamix.glb régénéré.")
    except subprocess.CalledProcessError as e:
        print(f"✗ Échec du build GLB ({e.returncode}) — vérifie le FBX.")


def lancer_tests():
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s",
                    "tests", "-v"])


MENU = """
================= MIKU-01 =================
 1) Lancer Miku        (viewer + social)
 2) Faire entrer un ami (bot sur le post)
 3) Démo de vie sociale (Miku + 3 amis)
 4) Démo fast food     (missions + marche réelle)
 5) Régénérer l'avatar (FBX -> GLB)
 6) Lancer les tests
 0) Quitter
==========================================="""


def main():
    while True:
        print(MENU)
        choix = input("Ton choix : ").strip()
        if choix == "1":
            lancer_miku()
        elif choix == "2":
            entrer_un_ami()
        elif choix == "3":
            demo_vie_sociale()
        elif choix == "4":
            demo_fastfood()
        elif choix == "5":
            regenerer_avatar()
        elif choix == "6":
            lancer_tests()
        elif choix in ("0", "", "q"):
            print("À plus !")
            return
        else:
            print("Choix inconnu — tape 0 à 6.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nÀ plus !")

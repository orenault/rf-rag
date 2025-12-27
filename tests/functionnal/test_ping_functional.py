import subprocess
import time
import requests
from pathlib import Path


def test_ping_functional():
    """
    Test fonctionnel complet du endpoint /ping.

    ⚙️ 1) démarre rf-rag serve en sous-processus
    ⏱ 2) attend que l'API soit réellement up
    🔍 3) envoie une requête GET /ping
    🧪 4) vérifie le payload
    🧹 5) stoppe proprement le serveur
    """

    # --- 1) Démarrage du serveur ---
    print("\n[STEP] Démarrage du serveur rf-rag...")
    process = subprocess.Popen(
        ["rf-rag", "serve"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    try:
        # --- 2) Attente active de l'API ---
        print("[STEP] Attente que le serveur soit UP...")

        ok = False
        for _ in range(30):  # 30 tentatives sur 5 secondes env.
            try:
                r = requests.get("http://127.0.0.1:8000/ping", timeout=0.2)
                if r.status_code == 200:
                    ok = True
                    break
            except Exception:
                time.sleep(0.2)

        assert ok, "Le serveur n'a pas répondu sur /ping"

        print("[INFO] Serveur UP ✓")

        # --- 3) Requête réelle sur /ping ---
        print("[STEP] Appel GET /ping ...")
        resp = requests.get("http://127.0.0.1:8000/ping")
        print(f"[DEBUG] Response status = {resp.status_code}")
        print(f"[DEBUG] Response JSON = {resp.json()}")

        assert resp.status_code == 200
        data = resp.json()

        # --- 4) Vérifications précises ---
        print("[STEP] Vérification du payload renvoyé...")
        assert data["status"] == "ok"
        assert "version" in data
        assert "name" in data

        print("[SUCCESS] Test fonctionnel /ping OK ✓")

    finally:
        # --- 5) On arrête le serveur ---
        print("[STEP] Arrêt du serveur...")
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()

        print("[INFO] Serveur arrêté ✓")

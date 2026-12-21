import os
import base64
import requests
import re

from playwright.sync_api import sync_playwright


# ==============================
# CONFIG
# ==============================
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

REPO = "srfcer/iptvsrf"
PATH = "canales.m3u"

API_URL = f"https://api.github.com/repos/{REPO}/contents/{PATH}"

HEADERS = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json"
}


# ==============================
# PANAMERICANA
# ==============================
def obtener_panamericana():

    import re
    from playwright.sync_api import sync_playwright

    stream = None

    with sync_playwright() as p:

        browser = p.chromium.launch(headless=True)

        page = browser.new_page(
            viewport={"width": 1920, "height": 1080}
        )

        def on_request(request):

            nonlocal stream

            url = request.url

            # Identificar exclusivamente Panamericana
            if (
                "dmcdn.net" in url
                and "xa50i1c" in url
                and ".m3u8" in url
                and "/live-" in url
            ):

                # Capturar URL completa hasta el primer .m3u8
                url_limpia = url.split(".m3u8")[0] + ".m3u8"

                # Admitir formatos antiguos y nuevos
                url_720 = re.sub(
                    r"live-(?:h264-)?\d+\.m3u8$",
                    "live-h264-720.m3u8"
                    if "live-h264-" in url_limpia
                    else "live-720.m3u8",
                    url_limpia
                )

                if stream is None:

                    stream = url_720

                    print("STREAM PANAMERICANA DETECTADO:")
                    print(stream)

        page.on("request", on_request)

        print("Abriendo Panamericana...")

        try:

            page.goto(
                "https://panamericana.pe/tvenvivo",
                wait_until="domcontentloaded",
                timeout=60000
            )

            page.wait_for_timeout(25000)

        except Exception as e:

            print("Error cargando pagina:", e)

        browser.close()

    if stream:
        print("URL FINAL:", stream)
    else:
        print("No se encontro el stream de Panamericana")

    return stream


# ==============================
# GITHUB
# ==============================
def obtener_m3u():

    r = requests.get(
        API_URL,
        headers=HEADERS
    )

    print("🔎 GitHub status:", r.status_code)

    data = r.json()

    if "content" not in data:
        print(data)
        raise Exception("Error leyendo GitHub")

    contenido = base64.b64decode(
        data["content"]
    ).decode()

    return contenido, data["sha"]


def subir(contenido, sha):

    payload = {
        "message": "Auto update Panamericana token",
        "content": base64.b64encode(
            contenido.encode()
        ).decode(),
        "sha": sha,
        "branch": "main"
    }

    r = requests.put(
        API_URL,
        headers=HEADERS,
        json=payload
    )

    print("✅ GitHub update:", r.status_code)
    print(r.text)


# ==============================
# ACTUALIZAR M3U
# ==============================
def actualizar_m3u(contenido, nueva_url):

    lineas = contenido.splitlines()

    for i, linea in enumerate(lineas):

        if 'tvg-id="PanamericanaTkns"' in linea:

            if i + 1 >= len(lineas):
                return contenido, False

            actual = lineas[i + 1].strip()

            print("➡️ URL actual:")
            print(actual)

            print("➡️ URL nueva:")
            print(nueva_url)

            if actual == nueva_url:
                print("✅ Sin cambios")
                return contenido, False

            print("🔄 Actualizando URL...")

            lineas[i + 1] = nueva_url

            return "\n".join(lineas), True

    print("⚠️ No se encontró PanamericanaTkns")

    return contenido, False


# ==============================
# MAIN
# ==============================
if __name__ == "__main__":

    if not GITHUB_TOKEN:
        raise Exception("❌ Falta GITHUB_TOKEN")

    nueva_url = obtener_panamericana()

    if not nueva_url:
        raise Exception(
            "❌ No se pudo obtener la URL de Panamericana"
        )

    contenido, sha = obtener_m3u()

    nuevo_contenido, cambio = actualizar_m3u(
        contenido,
        nueva_url
    )

    if cambio:
        print("\n🚀 Subiendo cambios...")
        subir(
            nuevo_contenido,
            sha
        )
    else:
        print("\n✅ Nada que actualizar")

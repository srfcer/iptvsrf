import os
import re
import base64
import requests

from playwright.sync_api import sync_playwright


# ==========================================
# CONFIGURACION
# ==========================================

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

REPO = "srfcer/iptvsrf"
BRANCH = "main"

PATH_CANALES = "canales.m3u"
PATH_MASTER = "panamericana_master.m3u8"

TVG_ID = 'tvg-id="PanamericanaTkns"'

PANAMERICANA_URL = "https://panamericana.pe/tvenvivo"

MASTER_PUBLIC_URL = (
    f"https://raw.githubusercontent.com/"
    f"{REPO}/{BRANCH}/{PATH_MASTER}"
)

GITHUB_API = f"https://api.github.com/repos/{REPO}/contents"

HEADERS = {
    "Authorization": f"Bearer {GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28"
}


# ==========================================
# 1. CAPTURAR VIDEO Y AUDIO
# ==========================================

def obtener_panamericana():

    video_url = None
    audio_url = None

    print("Abriendo Panamericana...")

    with sync_playwright() as p:

        browser = p.chromium.launch(headless=True)

        page = browser.new_page(
            viewport={
                "width": 1920,
                "height": 1080
            }
        )

        def on_request(request):

            nonlocal video_url, audio_url

            url = request.url

            if (
                "dmcdn.net" not in url
                or "xa50i1c" not in url
                or ".m3u8" not in url
            ):
                return

            # Conservar la URL hasta el primer .m3u8
            # sin duplicaciones posteriores.
            url_limpia = url.split(".m3u8")[0] + ".m3u8"

            # VIDEO H264
            if re.search(
                r"/live-h264-\d+\.m3u8$",
                url_limpia
            ):

                video_url = re.sub(
                    r"live-h264-\d+\.m3u8$",
                    "live-h264-720.m3u8",
                    url_limpia
                )

                print("VIDEO DETECTADO:")
                print(video_url)

            # AUDIO AAC
            elif re.search(
                r"/live-aac-\d+\.m3u8$",
                url_limpia
            ):

                audio_url = url_limpia

                print("AUDIO DETECTADO:")
                print(audio_url)

        page.on("request", on_request)

        try:

            page.goto(
                PANAMERICANA_URL,
                wait_until="domcontentloaded",
                timeout=60000
            )

            # Esperar solicitudes del reproductor.
            for _ in range(30):

                if video_url and audio_url:
                    break

                page.wait_for_timeout(1000)

        finally:

            browser.close()

    if not video_url:
        print("ERROR: No se detecto video.")

    if not audio_url:
        print("ERROR: No se detecto audio.")

    if not video_url or not audio_url:
        return None, None

    return video_url, audio_url


# ==========================================
# 2. GENERAR PLAYLIST MAESTRO
# ==========================================

def generar_master(video_url, audio_url):

    master = f"""#EXTM3U
#EXT-X-VERSION:3
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",NAME="Español",LANGUAGE="es",DEFAULT=YES,AUTOSELECT=YES,URI="{audio_url}"
#EXT-X-STREAM-INF:BANDWIDTH=3500000,AVERAGE-BANDWIDTH=2800000,RESOLUTION=1280x720,CODECS="avc1.64001f,mp4a.40.2",AUDIO="audio"
{video_url}
"""

    return master


# ==========================================
# 3. LEER ARCHIVOS DE GITHUB
# ==========================================

def obtener_archivo(path):

    url = f"{GITHUB_API}/{path}"

    respuesta = requests.get(
        url,
        headers=HEADERS,
        params={"ref": BRANCH},
        timeout=20
    )

    if respuesta.status_code == 404:
        return None, None

    respuesta.raise_for_status()

    data = respuesta.json()

    contenido = base64.b64decode(
        data["content"]
    ).decode("utf-8")

    return contenido, data["sha"]


# ==========================================
# 4. GUARDAR ARCHIVO EN GITHUB
# ==========================================

def guardar_archivo(path, contenido, sha):

    url = f"{GITHUB_API}/{path}"

    payload = {
        "message": f"Actualizar {path} - Panamericana",
        "content": base64.b64encode(
            contenido.encode("utf-8")
        ).decode("ascii"),
        "branch": BRANCH
    }

    if sha:
        payload["sha"] = sha

    respuesta = requests.put(
        url,
        headers=HEADERS,
        json=payload,
        timeout=30
    )

    respuesta.raise_for_status()

    print(f"GitHub actualizado: {path}")
    print("STATUS:", respuesta.status_code)


# ==========================================
# 5. ACTUALIZAR CANALES.M3U
# ==========================================

def actualizar_canales(contenido):

    lineas = contenido.splitlines(
        keepends=True
    )

    for i, linea in enumerate(lineas):

        if TVG_ID not in linea:
            continue

        if i + 1 >= len(lineas):
            raise Exception(
                "Panamericana no tiene URL debajo de EXTINF."
            )

        actual = lineas[i + 1].strip()

        if actual == MASTER_PUBLIC_URL:
            print("canales.m3u ya apunta al master.")
            return contenido, False

        # Conservar el salto de linea existente.
        original = lineas[i + 1]

        if original.endswith("\r\n"):
            salto = "\r\n"
        elif original.endswith("\n"):
            salto = "\n"
        else:
            salto = ""

        lineas[i + 1] = MASTER_PUBLIC_URL + salto

        print("Actualizando PanamericanaTkns.")

        return "".join(lineas), True

    raise Exception(
        'No se encontro tvg-id="PanamericanaTkns".'
    )


# ==========================================
# 6. PROCESO PRINCIPAL
# ==========================================

def main():

    if not GITHUB_TOKEN:
        raise Exception(
            "Falta la variable GITHUB_TOKEN."
        )

    print("===================================")
    print("ACTUALIZADOR PANAMERICANA")
    print("VIDEO 720P + AUDIO AAC")
    print("===================================")

    # Obtener streams
    video_url, audio_url = obtener_panamericana()

    if not video_url or not audio_url:
        raise Exception(
            "No se obtuvieron ambas pistas. "
            "GitHub no sera modificado."
        )

    # Generar playlist maestro
    nuevo_master = generar_master(
        video_url,
        audio_url
    )

    print("\nPLAYLIST MAESTRO GENERADO:")
    print(nuevo_master)

    # Leer master actual
    master_actual, master_sha = obtener_archivo(
        PATH_MASTER
    )

    # Leer lista principal
    canales_actual, canales_sha = obtener_archivo(
        PATH_CANALES
    )

    if canales_actual is None:
        raise Exception(
            "No existe canales.m3u en GitHub."
        )

    # Preparar actualizacion de canales
    nuevos_canales, cambio_canales = actualizar_canales(
        canales_actual
    )

    # Actualizar master
    if master_actual != nuevo_master:

        print("\nActualizando playlist maestro...")

        guardar_archivo(
            PATH_MASTER,
            nuevo_master,
            master_sha
        )

    else:

        print("\nPlaylist maestro sin cambios.")

    # Actualizar canales.m3u
    if cambio_canales:

        print("\nActualizando canales.m3u...")

        guardar_archivo(
            PATH_CANALES,
            nuevos_canales,
            canales_sha
        )

    else:

        print("\ncanales.m3u sin cambios.")

    print("\nPROCESO FINALIZADO.")


if __name__ == "__main__":
    main()

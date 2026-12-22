# =====================================================================
#  TURISUR · Lee la ubicación de los localizadores (tags) en Find Hub de Google y la manda al aplicativo.
#  Lo corre GitHub cada 15 minutos (.github/workflows/tags.yml). Usa la herramienta de Traccar
#  (google-find-hub-sync), descargada en la carpeta gfhs/.
#  Secretos: GOOGLE_TAGS_SECRETS (archivo secrets.json del inicio de sesión) y TAGS_TOKEN (clave del aplicativo).
#  Este repositorio es público: no se imprimen coordenadas, nombres de clientes ni claves en el registro.
# =====================================================================
import os, sys, io, contextlib, requests

BASE = os.environ['BASE'].rstrip('/')
TOKEN = os.environ['TAGS_TOKEN']
CAB = {'X-Tags-Token': TOKEN, 'Authorization': 'Bearer ' + TOKEN, 'User-Agent': 'turisur-tags'}
GFHS = os.path.abspath('gfhs')


def norm(s):
    return ' '.join(str(s).lower().split())


def callado(f, *a, **k):
    # La herramienta imprime coordenadas: en un repositorio público no deben quedar en el registro
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return f(*a, **k)


def main():
    r = requests.get(BASE + '/ubicacion-gps.php?a=pendientes', headers=CAB, timeout=30)
    r.raise_for_status()
    tags = r.json().get('tags') or []
    if not tags:
        print('No hay localizadores de viaje en este momento.')
        return
    sys.path.insert(0, GFHS)
    os.chdir(GFHS)
    with contextlib.redirect_stdout(io.StringIO()):
        import microservice as ms
        from NovaApi.ListDevices.nbe_list_devices import request_device_list
        from ProtoDecoders.decoder import parse_device_list_protobuf, get_canonic_ids

    quiero = {norm(t) for t in tags}
    dispositivos = callado(lambda: get_canonic_ids(parse_device_list_protobuf(request_device_list())))
    posiciones, faltan = [], set(quiero)
    for nombre, cid in dispositivos:
        if norm(nombre) not in quiero:
            continue
        faltan.discard(norm(nombre))
        try:
            loc = ms._get_latest_location(callado(ms._fetch_location, cid, timeout=40))
        except Exception as e:
            print(f'{nombre}: error al consultar ({type(e).__name__})')
            continue
        if not loc:
            print(f'{nombre}: Google no tiene ubicación reciente')
            continue
        posiciones.append({'nombre': nombre, 'lat': loc['latitude'], 'lon': loc['longitude'],
                           'precision': loc.get('accuracy'), 'hora': int(loc['time'])})
        # Diagnóstico sin coordenadas: hora del reporte (Colombia), de quién vino y precisión
        import datetime
        h = datetime.datetime.utcfromtimestamp(int(loc['time'])) - datetime.timedelta(hours=5)
        origen = 'celular propio' if loc.get('is_own_report') else 'red de Google (otros celulares)'
        print(f"{nombre}: ubicación leída · reporte de las {h:%d/%m %I:%M %p} · {origen} · ±{round(loc.get('accuracy') or 0)} m")
    for f in sorted(faltan):
        print(f'«{f}» no aparece en Find Hub con ese nombre: revise que se llame igual en el aplicativo')
    if posiciones:
        r = requests.post(BASE + '/ubicacion-gps.php', headers=CAB, json={'posiciones': posiciones}, timeout=30)
        r.raise_for_status()
        print('Guardadas en el aplicativo:', r.json().get('guardadas'))


if __name__ == '__main__':
    main()

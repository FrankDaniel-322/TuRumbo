"""Ejecuta los perfiles originales localmente y solo imprime conteos, nunca registros."""
import csv
import json
from app.integracion import crear_orientacion_local
from app.catalogo_manantial import RUTA_PERFILES
from app.agentes.analista import adaptar_perfil_csv
from app.contrato_publico import orientacion_publica


def main():
    flujo = crear_orientacion_local()
    with RUTA_PERFILES.open(encoding='utf-8-sig', newline='') as archivo:
        perfiles = list(csv.DictReader(archivo))
    verificados = 0
    for fila in perfiles:
        resultado = flujo.orientar(adaptar_perfil_csv(fila))
        publico = orientacion_publica(resultado)
        if publico['verificado'] and len(publico['caminos']) == 3:
            verificados += 1
    print(json.dumps({'perfiles': len(perfiles), 'orientaciones_verificadas': verificados,
                      'buscador': 'real', 'explicaciones': 'deterministas',
                      'proveedor_externo': False}))
    if verificados != 10:
        raise SystemExit(1)


if __name__ == '__main__':
    main()

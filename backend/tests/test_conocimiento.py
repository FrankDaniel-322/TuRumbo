import pytest
from app.conocimiento import CatalogoCSV, CatalogoEnMemoria
from app.demo import construir_demo, CATALOGO_DEMO


def test_repositorio_no_expone_mutaciones():
    repo = CatalogoEnMemoria({'DEMO-A': {'valor': [7]}})
    datos = repo.obtener(['DEMO-A'])
    datos['DEMO-A']['valor'].append(8)
    assert repo.obtener(['DEMO-A'])['DEMO-A']['valor'] == [7]


def test_csv_independiente_cargado_una_vez(tmp_path):
    path = tmp_path/'catalogo.csv'
    path.write_text('codigo,valor\nDEMO-A,7\n',encoding='utf-8-sig')
    repo = CatalogoCSV(path, lambda r: (r['codigo'], {'valor':int(r['valor'])}))
    path.write_text('codigo,valor\nDEMO-A,8\n',encoding='utf-8-sig')
    assert repo.obtener(['DEMO-A']) == {'DEMO-A':{'valor':7}}


def test_inyeccion_repositorio_externo():
    class Fuente:
        def obtener(self, ids):
            return {x: dict(CATALOGO_DEMO[x]) for x in ids}
    flujo, _ = construir_demo()
    flujo.repositorio = Fuente()
    assert flujo.orientar({})['verificado']

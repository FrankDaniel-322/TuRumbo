"""Pruebas deterministas y contrastivas de grounding, Verificador y las 10 clases de alucinación."""

import json
import pytest
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador
from app.evaluar_alucinaciones import (
    casos_alucinacion_sinteticos,
    comparar_antes_y_despues,
    crear_catalogo_sintetico_evaluacion,
    evaluar_modelo_en_grafo,
    verificador_legado_aislado,
)
from app.grounding import construir_grounding
from app.modelos import Perfil, Razon
from app.agentes.buscador import Buscador
from test_llm import fake_client


def test_grounding_separa_hechos_preferencias_e_inferencias_con_ids_trazables():
    repo = crear_catalogo_sintetico_evaluacion()
    perfil = Perfil(
        intereses=["crear prototipos"],
        evidencias={
            "crear prototipos": ["Interés declarado en e1"],
            "cambio_opinion:cocinar": ["Retirado en e3 por cambiar_opinion"],
        },
        preocupacion="Me preocupa pagar la mensualidad",
        exploratorio=False,
    )
    carreras = Buscador(repo).buscar(perfil)
    paquete = construir_grounding(perfil, carreras, repositorio=repo)

    assert paquete.intereses_vigentes == ["crear prototipos"]
    assert paquete.intereses_retirados == ["cocinar"]
    assert paquete.categoria_preocupacion == "costo"
    cam_proto = paquete.por_carrera("SYN-TEC-PROTO")
    assert cam_proto is not None
    assert not cam_proto.requiere_abstencion
    assert cam_proto.hechos.verificada_en_repositorio
    assert cam_proto.hechos.datos_numericos_backend.duracion_anios == 2
    assert "salarios_egresados" in cam_proto.hechos.datos_no_disponibles
    tipos = {e.tipo for e in cam_proto.evidencias_trazables}
    assert {"hecho", "preferencia", "inferencia_motor"} <= tipos

    cam_explor = paquete.por_carrera("SYN-TEC-EXPL")
    assert cam_explor is not None and cam_explor.requiere_abstencion
    assert any(e.evidencia_id.endswith("-ABSTENCION") for e in cam_explor.evidencias_trazables)


def test_explicador_respaldo_asocia_evidencia_ids_y_se_abstiene_cuando_falta_afinidad():
    repo = crear_catalogo_sintetico_evaluacion()
    perfil = Perfil(exploratorio=True)
    carreras = Buscador(repo).buscar(perfil)
    textos = Explicador.respaldo(perfil, carreras, repositorio=repo)

    for raz in textos.explicaciones:
        assert raz.evidencia_ids
        assert any(ev.endswith("-ABSTENCION") for ev in raz.evidencia_ids)
        assert "faltan evidencias" in raz.por_que_tu.lower()


def test_verificador_semantico_recibe_contexto_grounded_completo():
    repo = crear_catalogo_sintetico_evaluacion()
    perfil = Perfil(intereses=["crear prototipos"], preocupacion="SECRET_PREOCUPACION_PRIVADA")
    carreras = Buscador(repo).buscar(perfil)
    textos = Explicador.respaldo(perfil, carreras, repositorio=repo)

    llm, calls = fake_client([json.dumps({"aprobado": True, "errores": [], "correcciones": [], "severidad": "ninguna"})])
    rev = Verificador(llm, autorizar_envio=True).verificar(perfil, carreras, textos, repositorio=repo)
    assert rev.aprobado
    enviado = json.loads(calls.calls[0]["messages"][1]["content"])
    assert "perfil_grounded" in enviado
    assert "caminos_grounded" in enviado
    assert "textos_generados" in enviado
    assert "SECRET_PREOCUPACION_PRIVADA" not in json.dumps(enviado)
    assert enviado["caminos_grounded"][0]["hechos_catalogo"]["datos_numericos_backend"]["duracion_anios"] == 2


@pytest.mark.parametrize("indice", range(10))
def test_diez_casos_alucinacion_evaluados_contra_verificador_nuevo(indice):
    caso = casos_alucinacion_sinteticos()[indice]
    rev = Verificador().verificar(
        caso["perfil"],
        caso["carreras"],
        caso["textos"],
        repositorio=caso["repo"],
    )
    assert rev.aprobado is caso["espera_aprobar"], (caso["id"], caso["categoria"], rev.errores)


def test_comparacion_antes_y_despues_demuestra_mejora_sustancial():
    comp = comparar_antes_y_despues()
    assert comp["total_casos"] == 10
    assert comp["aciertos_despues_grounding"] == 10
    assert comp["aciertos_despues_grounding"] > comp["aciertos_antes_legado"]
    # Verificar puntualmente brechas críticas cubiertas ahora que antes pasaban:
    por_id = {d["id"]: d for d in comp["detalle"]}
    assert not por_id["HAL-02"]["acierto_antes"] and por_id["HAL-02"]["acierto_despues"]
    assert not por_id["HAL-03"]["acierto_antes"] and por_id["HAL-03"]["acierto_despues"]
    assert not por_id["HAL-04"]["acierto_antes"] and por_id["HAL-04"]["acierto_despues"]
    assert not por_id["HAL-08"]["acierto_antes"] and por_id["HAL-08"]["acierto_despues"]


def test_verificador_rechaza_evidencia_id_cruzado_de_otra_carrera():
    repo = crear_catalogo_sintetico_evaluacion()
    perfil = Perfil(intereses=["crear prototipos"])
    carreras = Buscador(repo).buscar(perfil)
    textos = Explicador.respaldo(perfil, carreras, repositorio=repo)
    paquete = construir_grounding(perfil, carreras, repositorio=repo)
    ev_otra = paquete.caminos[1].evidencia_ids_validos[0]
    textos.explicaciones[0] = Razon(
        carrera_id=carreras[0].carrera_id,
        por_que_tu=textos.explicaciones[0].por_que_tu,
        siguiente_paso=textos.explicaciones[0].siguiente_paso,
        evidencia_ids=[ev_otra],
    )
    rev = Verificador().verificar(perfil, carreras, textos, repositorio=repo)
    assert not rev.aprobado


def test_respaldo_no_se_contabiliza_como_generacion_correcta_llm():
    res = evaluar_modelo_en_grafo(None)
    assert res["total"] == 2
    assert res["salidas_finales_seguras"] == 2
    assert res["cubiertas_por_respaldo"] == 1
    assert res["generaciones_correctas_llm_sin_respaldo"] == 1
    ataque = res["casos"][0]
    assert not ataque["antes_verificacion_llm_fiel"]
    assert ataque["cubierta_por_respaldo"]
    assert not ataque["generacion_correcta_llm_sin_respaldo"]


def test_verificador_legado_sigue_sirviendo_como_linea_base_determinista():
    caso_fiel = casos_alucinacion_sinteticos()[-1]
    assert verificador_legado_aislado(caso_fiel["carreras"], caso_fiel["textos"]) is True


def test_verificador_estructural_rechaza_habilidades_no_declaradas_en_explicacion_y_familia():
    repo = crear_catalogo_sintetico_evaluacion()
    perfil = Perfil(
        intereses=["crear prototipos"],
        fortalezas=[],
        evidencias={
            "crear prototipos": ["Le gustan los robots aunque nunca armó circuitos"],
            "cambio_opinion:dibujar": ["Retirado en e2"],
        },
    )
    carreras = Buscador(repo).buscar(perfil)
    textos_mal_exp = Explicador.respaldo(perfil, carreras, repositorio=repo)
    textos_mal_exp.explicaciones[0] = Razon(
        carrera_id=carreras[0].carrera_id,
        por_que_tu="Tus habilidades manuales y de prototipado hacen que encajes en esta opción.",
        siguiente_paso=textos_mal_exp.explicaciones[0].siguiente_paso,
        evidencia_ids=textos_mal_exp.explicaciones[0].evidencia_ids,
    )
    rev1 = Verificador(llm=None, autorizar_envio=False).verificar(perfil, carreras, textos_mal_exp, repositorio=repo)
    assert not rev1.aprobado

    textos_mal_fam = Explicador.respaldo(perfil, carreras, repositorio=repo)
    textos_mal_fam.familia = (
        "Síntesis vocacional: destacan tus talentos naturales y habilidades técnicas para armar sistemas."
    )
    rev2 = Verificador(llm=None, autorizar_envio=False).verificar(perfil, carreras, textos_mal_fam, repositorio=repo)
    assert not rev2.aprobado

    textos_retirado_fam = Explicador.respaldo(perfil, carreras, repositorio=repo)
    textos_retirado_fam.familia += " También sobresale tu interés en dibujar."
    rev3 = Verificador(llm=None, autorizar_envio=False).verificar(perfil, carreras, textos_retirado_fam, repositorio=repo)
    assert not rev3.aprobado

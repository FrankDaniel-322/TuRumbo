"""Pruebas del banco definitivo de 11 preguntas, área adaptativa, Bloque C y modos HTTP."""

import io
import json
from types import SimpleNamespace

from dotenv import dotenv_values
from fastapi.testclient import TestClient
import pytest

from app.agentes.analista import Analista
from app.agentes.entrevistador import Entrevistador
from app.catalogo_manantial import RUTA_CARRERAS, cargar_catalogo, mapa_etiquetas_por_area, vocabulario_manantial
from app.conocimiento import CatalogoEnMemoria
from app.dialogo import BancoPreguntas, SesionConversacion, seleccionar_area_bloque_b
from app.integracion import crear_orientacion_externa_sintetica, crear_orientacion_local
from app.llm import LLMClient, LLMConfig
from app.main import RUTA_BANCO_DEMO, RUTA_BANCO_POR_DEFECTO, crear_app
from app.modelos import SLUGS_AREA_BLOQUE_B
from app.preocupaciones import categorizar_preocupacion
from app.proveedores import BASES, estado_proveedores_env
from app.verificar_configuracion import verificar
from app.vocabulario import Vocabulario


class _TransporteStub:
    """Transporte determinista reutilizable para probar Ollama loopback y proveedores externos."""

    def __init__(self, respuestas: list[object]):
        self.chat = SimpleNamespace(completions=self)
        self._respuestas = list(respuestas)
        self.llamadas: list[dict] = []

    def create(self, **kwargs):
        self.llamadas.append(kwargs)
        siguiente = self._respuestas.pop(0)
        if isinstance(siguiente, BaseException):
            raise siguiente
        contenido = siguiente if isinstance(siguiente, str) else json.dumps(siguiente, ensure_ascii=False)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=contenido))],
            usage=SimpleNamespace(prompt_tokens=600, completion_tokens=80, total_tokens=680),
        )


def _catalogo_y_banco_sinteticos():
    datos = {
        "SINT-01": {
            "nombre": "Diseño Digital Sintético",
            "tipo": "Programa técnico",
            "area": "Arte y diseño",
            "duracion_anios": 3,
            "pension_mensual_min_soles_ref": 0,
            "pension_mensual_max_soles_ref": 450,
            "requisitos": "Secundaria completa",
            "cursos_relacionados": "Arte y Cultura; Matemática",
            "intereses_afines": "crear prototipos; diseño; dibujar; creatividad",
            "salidas_laborales": "Diseñador visual de prueba",
            "opcion_publica_o_gratuita": True,
        },
        "SINT-02": {
            "nombre": "Ingeniería de Materiales Sintética",
            "tipo": "Carrera universitaria",
            "area": "Ingeniería",
            "duracion_anios": 5,
            "pension_mensual_min_soles_ref": 120,
            "pension_mensual_max_soles_ref": 900,
            "requisitos": "Secundaria completa",
            "cursos_relacionados": "Ciencia y Tecnología; Matemática",
            "intereses_afines": "explorar materiales; construcción; circuitos",
            "salidas_laborales": "Analista de laboratorio sintético",
            "opcion_publica_o_gratuita": False,
        },
        "SINT-03": {
            "nombre": "Desarrollo de Software Sintético",
            "tipo": "Programa técnico",
            "area": "Tecnología",
            "duracion_anios": 3,
            "pension_mensual_min_soles_ref": 80,
            "pension_mensual_max_soles_ref": 500,
            "requisitos": "Secundaria completa",
            "cursos_relacionados": "Matemática; Educación para el Trabajo",
            "intereses_afines": "programar; crear aplicaciones; tecnología",
            "salidas_laborales": "Desarrollador junior sintético",
            "opcion_publica_o_gratuita": False,
        },
    }
    catalogo = CatalogoEnMemoria(datos)
    banco = BancoPreguntas.cargar(RUTA_BANCO_DEMO)
    etiquetas = {"crear prototipos", "explorar materiales", "programar", "diseño", "tecnología"}
    vocab = Vocabulario(etiquetas, {"creatividad", "lógica"})
    return catalogo, banco, vocab


reales = pytest.mark.skipif(not RUTA_CARRERAS.exists(), reason="CSV de Manantial no disponibles localmente")


@reales
def test_banco_definitivo_11_preguntas_validado_contra_manantial():
    banco = BancoPreguntas.cargar(RUTA_BANCO_POR_DEFECTO)
    assert banco.es_adaptativo is True
    assert banco.demostracion is False
    assert banco.total_preguntas == 11
    assert [p.id for p in banco.bloque_a] == ["a1", "a2", "a3", "a4", "a5"]
    assert set(banco.bloque_b) == set(SLUGS_AREA_BLOQUE_B.values())
    assert [p.id for p in banco.bloque_c] == ["c1", "c2", "c3", "c4"]

    cat = cargar_catalogo(RUTA_CARRERAS)
    vocab = vocabulario_manantial(cat)
    etiquetas_banco = {e for p in banco.todas_las_preguntas() for o in p.alternativas for e in o.etiquetas}
    assert etiquetas_banco == vocab.intereses
    assert etiquetas_banco <= vocab.intereses


@reales
def test_seleccion_determinista_area_valeria_empate_y_vacio():
    banco = BancoPreguntas.cargar(RUTA_BANCO_POR_DEFECTO)
    cat = cargar_catalogo(RUTA_CARRERAS)
    mapa = mapa_etiquetas_por_area(cat)
    areas = list(banco.bloque_b)

    # Caso Valeria (preguntas_turumbo.md): A1=A, A2=A, A3=A, A4=D, A5=C -> Arte y diseño
    historial_valeria = [
        {"pregunta_id": "a1", "etiquetas_interpretadas": ["dibujar", "creatividad", "diseño"]},
        {"pregunta_id": "a2", "etiquetas_interpretadas": ["diseño", "creatividad"]},
        {"pregunta_id": "a3", "etiquetas_interpretadas": ["creatividad", "crear aplicaciones"]},
        {"pregunta_id": "a4", "etiquetas_interpretadas": ["medios", "sociedad", "justicia"]},
        {"pregunta_id": "a5", "etiquetas_interpretadas": ["negocios", "redes sociales", "emprender"]},
    ]
    vigentes_valeria = [t for h in historial_valeria for t in h["etiquetas_interpretadas"]]
    area_val, det_val = seleccionar_area_bloque_b(historial_valeria, vigentes_valeria, areas, mapa)
    assert area_val == "Arte y diseño"
    assert det_val["motivo"] == "mayor_puntaje_proporcional_catalogo"

    # Empate exacto entre dos áreas: se resuelve por la respuesta más reciente (a5 -> a1)
    mapa_empate = {
        "tag_arte": {"Arte y diseño": 1},
        "tag_tec": {"Tecnología": 1},
    }
    h_tec_reciente = [
        {"pregunta_id": "a1", "etiquetas_interpretadas": ["tag_arte"]},
        {"pregunta_id": "a5", "etiquetas_interpretadas": ["tag_tec"]},
    ]
    area_e1, det_e1 = seleccionar_area_bloque_b(h_tec_reciente, ["tag_arte", "tag_tec"], areas, mapa_empate)
    assert area_e1 == "Tecnología"
    assert det_e1["motivo"] == "desempate_reciente_a5"

    h_arte_reciente = [
        {"pregunta_id": "a1", "etiquetas_interpretadas": ["tag_tec"]},
        {"pregunta_id": "a5", "etiquetas_interpretadas": ["tag_arte"]},
    ]
    area_e2, det_e2 = seleccionar_area_bloque_b(h_arte_reciente, ["tag_arte", "tag_tec"], areas, mapa_empate)
    assert area_e2 == "Arte y diseño"
    assert det_e2["motivo"] == "desempate_reciente_a5"

    # Sin etiquetas en Bloque A: respaldo reproducible ordenado alfabéticamente
    area_vacia, det_vacia = seleccionar_area_bloque_b([], [], areas, mapa)
    assert area_vacia == sorted(areas)[0]
    assert det_vacia["motivo"] == "sin_etiquetas_bloque_a_respaldo_orden"


@reales
def test_mapeo_bloque_c_notas_presupuesto_preferencia_y_preocupacion():
    cat = cargar_catalogo(RUTA_CARRERAS)
    vocab = vocabulario_manantial(cat)
    analista = Analista(vocab)

    # C4 G ("No saber qué elegir") y "no saber" -> indecision
    assert categorizar_preocupacion("No saber qué elegir") == "indecision"
    assert categorizar_preocupacion("no saber") == "indecision"

    # C2 A (S/ 0) -> presupuesto_max_soles == 0.0 (conocido, no None)
    p_cero = analista.analizar({"presupuesto_rango": "0", "presupuesto_mensual_soles": 0})
    assert p_cero.presupuesto_max_soles == 0.0

    # C2 B y C -> 500 y 1000
    assert analista.analizar({"presupuesto_rango": "0-500"}).presupuesto_max_soles == 500.0
    assert analista.analizar({"presupuesto_rango": "500-1000"}).presupuesto_max_soles == 1000.0

    # C2 D ("1000+") y E ("no-se") -> None (ni cero ni límite superior inventado)
    assert analista.analizar({"presupuesto_rango": "1000+"}).presupuesto_max_soles is None
    assert analista.analizar({"presupuesto_rango": "no-se"}).presupuesto_max_soles is None


@reales
def test_diferenciacion_estricta_local_vs_externo_con_manantial():
    banco = BancoPreguntas.cargar(RUTA_BANCO_POR_DEFECTO)
    cat = cargar_catalogo(RUTA_CARRERAS)
    vocab = vocabulario_manantial(cat)

    # Manantial CSV no acepta externo_sintetico
    with pytest.raises(ValueError):
        crear_orientacion_local(RUTA_CARRERAS, opciones=banco.mapa_opciones(), modo_ia="externo_sintetico")
    with pytest.raises(ValueError):
        crear_orientacion_externa_sintetica(cat, vocabulario=vocab, opciones=banco.mapa_opciones(), env={"LLM_EXTERNAL_APPROVED": "true"})

    # El banco definitivo (demostracion=False) bloquea permitir_llm_sintetico=True y exige Ollama loopback para permitir_llm_local=True
    llm_remoto = LLMClient(LLMConfig("openai/gpt-oss-120b", "k", base_url="https://api.groq.com/openai/v1"), _TransporteStub([]))
    ent_remoto = Entrevistador(llm_remoto, vocab.intereses)
    with pytest.raises(ValueError):
        SesionConversacion(banco, ent_remoto, permitir_llm_sintetico=True, catalogo=cat)
    with pytest.raises(ValueError):
        SesionConversacion(banco, ent_remoto, permitir_llm_local=True, catalogo=cat)


def test_credenciales_env_presentes_sin_exponer_valores(tmp_path):
    env_sintetico = tmp_path / ".env"
    env_sintetico.write_text(
        "\n".join(
            [
                "GROQ_API_KEY=gsk-clave-ficticia-sintetica",
                "OPENROUTER_API_KEY=sk-or-clave-ficticia-sintetica",
                "OPENAI_API_KEY=sk-clave-ficticia-sintetica",
                "LANGSMITH_API_KEY=lsv2-clave-ficticia-sintetica",
                "LANGSMITH_TRACING=false",
                "LLM_EXTERNAL_APPROVED=false",
                "LLM_STUDENT_PRODUCTION_APPROVED=false",
            ]
        ),
        encoding="utf-8",
    )
    valores = dotenv_values(stream=io.StringIO(env_sintetico.read_text(encoding="utf-8-sig")), interpolate=False)
    resumen = estado_proveedores_env(valores)
    diag = verificar(valores)
    assert resumen["credenciales_presentes"] == {"groq": True, "openrouter": True, "openai": True, "langsmith": True}
    assert resumen["tracing_deshabilitado"] is True
    assert diag["aprobacion_externa"] is False
    assert diag["estudiantes_deshabilitados"] is True
    assert diag["inferencias_ejecutadas"] == 0


@pytest.mark.parametrize(
    ("proveedor", "modelo"),
    [
        ("groq", "openai/gpt-oss-120b"),
        ("openrouter", "openai/gpt-oss-120b:free"),
        ("openai", "gpt-4.1-mini"),
    ],
)
def test_proveedores_externos_configurables_exclusivamente_con_fixtures_sinteticas(proveedor: str, modelo: str):
    catalogo, banco_demo, vocab = _catalogo_y_banco_sinteticos()
    configs_capturadas: list[LLMConfig] = []

    tr_reaccion = _TransporteStub(
        [{"frase": "Qué buena iniciativa explorar tecnología.", "etiquetas": ["programar"], "alerta_bienestar": False}]
    )

    def fabrica(config: LLMConfig):
        configs_capturadas.append(config)
        return LLMClient(config, tr_reaccion)

    env = {
        "LLM_EXTERNAL_APPROVED": "true",
        "LLM_OPERATION_MODE": "pruebas_sinteticas",
        "LLM_STUDENT_PRODUCTION_APPROVED": "false",
        "LLM_APPROVED_MODELS": json.dumps({proveedor: [modelo]}),
        f"{proveedor.upper()}_API_KEY": "clave-sintetica-no-real",
        "LANGSMITH_TRACING": "false",
        "LANGCHAIN_TRACING_V2": "false",
    }
    flujo = crear_orientacion_externa_sintetica(
        catalogo,
        vocabulario=vocab,
        opciones=banco_demo.mapa_opciones(),
        proveedor=proveedor,
        modelo=modelo,
        env=env,
        fabrica=fabrica,
        autorizar_redaccion=False,
    )
    assert configs_capturadas[0].base_url == BASES[proveedor]
    assert configs_capturadas[0].model == modelo

    app = crear_app(flujo, perfiles={}, banco=banco_demo, modo_ia="externo_sintetico")
    with TestClient(app) as c:
        reac = c.post("/api/reaccion", json={"pregunta_id": "a1", "texto_libre": "Me gusta programar"})
        assert reac.status_code == 200
        assert reac.headers["X-TuRumbo-IA-Modo"] == "externo_sintetico"
        assert reac.headers["X-TuRumbo-IA-Origen"] == "llm"
        assert reac.json()["etiquetas"] == ["programar"]

        # /api/demo/{id} queda bloqueado si el modo es externo_sintetico
        assert c.get("/api/demo/P01").status_code == 503


@reales
def test_recorrido_http_completo_definitivo_11_preguntas_determinista():
    with TestClient(crear_app(modo_ia="determinista")) as c:
        inicio = c.post("/api/conversaciones")
        assert inicio.status_code == 200
        assert inicio.headers["X-TuRumbo-IA-Modo"] == "determinista"
        assert inicio.headers["X-TuRumbo-IA-Origen"] == "determinista"
        d = inicio.json()
        cid = d["conversacion_id"]
        assert d["banco"]["demostracion"] is False
        assert d["progreso"] == {"respondidas": 0, "total": 11}
        assert d["siguiente_pregunta"]["id"] == "a1"
        assert d["area_adaptativa"] is None

        # Bloque A (recorrido Valeria -> Arte y diseño)
        for pid, op in [("a1", "A"), ("a2", "A"), ("a3", "A"), ("a4", "D"), ("a5", "C")]:
            assert d["siguiente_pregunta"]["id"] == pid
            r = c.post(
                f"/api/conversaciones/{cid}/respuestas",
                json={"turno_id": d["turno_id"], "pregunta_id": pid, "opciones": [op]},
            )
            assert r.status_code == 200
            d = r.json()

        # Bloque B adaptativo (Arte y diseño)
        assert d["area_adaptativa"] == "Arte y diseño"
        assert d["progreso"] == {"respondidas": 5, "total": 11}
        for pid, op in [("b1_arte_diseno", "B"), ("b2_arte_diseno", "B")]:
            assert d["siguiente_pregunta"]["id"] == pid
            r = c.post(
                f"/api/conversaciones/{cid}/respuestas",
                json={"turno_id": d["turno_id"], "pregunta_id": pid, "opciones": [op]},
            )
            assert r.status_code == 200
            d = r.json()

        # Bloque C: c1 notas (incluyendo "No sé"), c2 presupuesto desconocido ("E"), c3 preferencia, c4 preocupación ("G")
        assert d["siguiente_pregunta"]["id"] == "c1"
        assert d["siguiente_pregunta"]["tipo_respuesta"] == "notas_cursos"
        # Curso desconocido -> 422 sin eco
        inval_curso = c.post(
            f"/api/conversaciones/{cid}/respuestas",
            json={"turno_id": d["turno_id"], "pregunta_id": "c1", "notas": {"CursoInexistente": "AD"}},
        )
        assert inval_curso.status_code == 422
        assert "CursoInexistente" not in inval_curso.text

        r_c1 = c.post(
            f"/api/conversaciones/{cid}/respuestas",
            json={
                "turno_id": d["turno_id"],
                "pregunta_id": "c1",
                "notas": {"Arte y Cultura": "AD", "Matemática": "A", "Inglés": "No sé"},
            },
        )
        assert r_c1.status_code == 200
        d = r_c1.json()
        for pid, op in [("c2", "E"), ("c3", "B"), ("c4", "G")]:
            assert d["siguiente_pregunta"]["id"] == pid
            r = c.post(
                f"/api/conversaciones/{cid}/respuestas",
                json={"turno_id": d["turno_id"], "pregunta_id": pid, "opciones": [op]},
            )
            assert r.status_code == 200
            d = r.json()

        assert d["estado_conversacion"] == "lista_para_orientar"
        assert d["progreso"] == {"respondidas": 11, "total": 11}

        orient = c.post(f"/api/conversaciones/{cid}/orientar")
        assert orient.status_code == 200
        assert orient.headers["X-TuRumbo-IA-Modo"] == "determinista"
        o_data = orient.json()
        assert o_data["resultado"]["estado"] == "orientacion"
        assert o_data["resultado"]["verificado"] is True
        assert len(o_data["resultado"]["caminos"]) == 3

        # Verificar internamente que "No sé" en Inglés no se guardó y C2=E quedó como None
        ses = c.app.state.sesiones_chat.obtener(cid)
        assert "Inglés" not in ses._notas
        assert ses._notas == {"Arte y Cultura": "AD", "Matemática": "A"}
        assert ses._presupuesto_rango == "no-se"
        assert ses._presupuesto_mensual_soles is None
        assert ses._preferencia == "programa técnico"
        assert ses._preocupacion == "No saber qué elegir"


@reales
def test_http_ollama_local_interviene_realmente_y_distingue_respaldo():
    cat = cargar_catalogo(RUTA_CARRERAS)
    banco = BancoPreguntas.cargar(RUTA_BANCO_POR_DEFECTO)
    vocab = vocabulario_manantial(cat)

    # Simulamos transporte Ollama en loopback (127.0.0.1:11434) verificando llamadas reales vs respaldo.
    tr_ok = _TransporteStub(
        [
            {"frase": "Qué genial que explores programación.", "etiquetas": ["programar"], "alerta_bienestar": False},
            {
                "intencion": "responder",
                "actividades_declaradas": ["programar videojuegos"],
                "etiquetas": ["programar"],
                "retirar_etiquetas": [],
                "requiere_conservar_turno": False,
                "frase": "Excelente interés por programar desde cero.",
                "respuesta_duda": "",
                "transicion": "Sigamos con el próximo escenario.",
                "redaccion_id": "base",
                "alerta_bienestar": False,
            },
            ConnectionError("Ollama detenido"),
            ConnectionError("Ollama detenido"),
        ]
    )
    cliente_ollama = LLMClient(
        LLMConfig("qwen3:4b-instruct-2507-q4_K_M", "ollama-local", base_url="http://127.0.0.1:11434/v1"),
        tr_ok,
    )
    flujo = crear_orientacion_local(
        RUTA_CARRERAS,
        opciones=banco.mapa_opciones(),
        modo_ia="ollama_local",
        llm_cliente=cliente_ollama,
        autorizar_redaccion_ollama=False,
    )

    with TestClient(crear_app(flujo, perfiles={}, banco=banco, modo_ia="ollama_local")) as c:
        reac = c.post("/api/reaccion", json={"pregunta_id": "a4", "texto_libre": "Programo juegos sencillos"})
        assert reac.status_code == 200
        assert reac.headers["X-TuRumbo-IA-Modo"] == "ollama_local"
        assert reac.headers["X-TuRumbo-IA-Origen"] == "llm"
        assert reac.json()["etiquetas"] == ["programar"]

        inicio = c.post("/api/conversaciones").json()
        cid = inicio["conversacion_id"]
        r1 = c.post(
            f"/api/conversaciones/{cid}/respuestas",
            json={"turno_id": inicio["turno_id"], "pregunta_id": "a1", "texto_libre": "Me pongo a programar"},
        )
        assert r1.status_code == 200
        assert r1.headers["X-TuRumbo-IA-Modo"] == "ollama_local"
        assert r1.headers["X-TuRumbo-IA-Origen"] == "llm"
        assert r1.json()["reaccion_rumbo"] == "Excelente interés por programar desde cero."

        # Turno siguiente cuando el transporte local falla -> cabecera exacta "respaldo"
        r2 = c.post(
            f"/api/conversaciones/{cid}/respuestas",
            json={"turno_id": r1.json()["turno_id"], "pregunta_id": "a2", "texto_libre": "Reviso datos del grupo"},
        )
        assert r2.status_code == 200
        assert r2.headers["X-TuRumbo-IA-Modo"] == "ollama_local"
        assert r2.headers["X-TuRumbo-IA-Origen"] == "respaldo"


@reales
def test_verificador_no_marca_falso_positivo_si_un_nombre_es_subcadena_de_otro():
    from app.agentes.verificador import Verificador
    from app.modelos import Razon, Textos

    cat = cargar_catalogo(RUTA_CARRERAS)
    datos = cat.obtener(["C19", "C39", "C26"])
    carreras = [
        {"carrera_id": "C19", "ranking": 1, "puntaje": 0.9, "datos_catalogo": datos["C19"], "evidencias": ["Intereses en común: creatividad"]},
        {"carrera_id": "C39", "ranking": 2, "puntaje": 0.85, "datos_catalogo": datos["C39"], "evidencias": ["Intereses en común: creatividad"]},
        {"carrera_id": "C26", "ranking": 3, "puntaje": 0.8, "datos_catalogo": datos["C26"], "evidencias": ["Intereses en común: dibujar"]},
    ]
    from app.modelos import Carrera, Perfil

    perfil = Perfil(intereses=["creatividad", "dibujar"])
    objs = [Carrera.model_validate(c) for c in carreras]
    textos = Textos(
        explicaciones=[
            Razon(carrera_id="C19", por_que_tu="Conecta con tu creatividad en proyectos de Marketing.", siguiente_paso="Explora el plan."),
            Razon(carrera_id="C39", por_que_tu="El Marketing Digital y Publicidad conecta con creatividad.", siguiente_paso="Explora campañas."),
            Razon(carrera_id="C26", por_que_tu="Tu interés por dibujar encaja con Diseño Gráfico.", siguiente_paso="Arma un portafolio."),
        ],
        respuesta_preocupacion="Avanza paso a paso comparando opciones.",
        familia="Conversen sobre estas tres alternativas.",
    )
    rev = Verificador().verificar(perfil, objs, textos, repositorio=cat)
    assert rev.aprobado is True, rev.errores


def test_verificador_acepta_mencion_fiel_de_requisito_del_catalogo():
    from app.agentes.verificador import Verificador
    from app.modelos import Carrera, Perfil, Razon, Textos

    cat, _, _ = _catalogo_y_banco_sinteticos()
    datos = cat.obtener(["SINT-01", "SINT-02", "SINT-03"])
    perfil = Perfil(intereses=["crear prototipos"])
    carreras = [
        Carrera(carrera_id="SINT-01", ranking=1, puntaje=0.9, datos_catalogo=datos["SINT-01"], evidencias=["Intereses en común: crear prototipos"]),
        Carrera(carrera_id="SINT-02", ranking=2, puntaje=0.4, datos_catalogo=datos["SINT-02"], evidencias=["Alternativa para explorar: sin coincidencias"], opcion_para_explorar=True),
        Carrera(carrera_id="SINT-03", ranking=3, puntaje=0.3, datos_catalogo=datos["SINT-03"], evidencias=["Alternativa para explorar: sin coincidencias"], opcion_para_explorar=True),
    ]
    textos = Textos(
        explicaciones=[
            Razon(carrera_id="SINT-01", por_que_tu="Conecta con tu interés por crear prototipos.", siguiente_paso="Revisa el requisito de ingreso con tu familia."),
            Razon(carrera_id="SINT-02", por_que_tu="Faltan evidencias de afinidad; es una opción para explorar.", siguiente_paso="Revisa sus cursos."),
            Razon(carrera_id="SINT-03", por_que_tu="Faltan evidencias de afinidad; es una opción para explorar.", siguiente_paso="Consulta su plan."),
        ],
        respuesta_preocupacion="Compara opciones con calma.",
        familia="Conversen sobre estas alternativas.",
    )
    rev = Verificador().verificar(perfil, carreras, textos, repositorio=cat)
    assert rev.aprobado is True, rev.errores


def test_configuracion_por_agente_groq_y_bloqueo_externo_con_banco_definitivo(monkeypatch, tmp_path):
    from app.proveedores import combinar_entorno_externo_seguro

    env_seg = tmp_path / ".env"
    env_seg.write_text("GROQ_API_KEY=clave-ficticia-test\nLANGSMITH_TRACING=true\n", encoding="utf-8")

    # Bloquea modo estudiantes reales
    with pytest.raises(ValueError):
        combinar_entorno_externo_seguro(
            env_seg,
            overrides={"LLM_OPERATION_MODE": "produccion_estudiantes"},
        )
    with pytest.raises(ValueError):
        combinar_entorno_externo_seguro(
            env_seg,
            overrides={"LLM_STUDENT_PRODUCTION_APPROVED": "true"},
        )

    combinado = combinar_entorno_externo_seguro(
        env_seg,
        overrides={
            "LLM_EXTERNAL_APPROVED": "true",
            "LLM_OPERATION_MODE": "pruebas_sinteticas",
            "LLM_PROVIDER": "groq",
            "GROQ_MODEL": "openai/gpt-oss-120b",
            "LLM_ENTREVISTADOR_MODEL": "openai/gpt-oss-120b",
            "LLM_ANALISTA_MODEL": "openai/gpt-oss-120b",
            "LLM_EXPLICADOR_MODEL": "qwen/qwen3.8-27b",
            "LLM_VERIFICADOR_MODEL": "qwen/qwen3.8-27b",
            "LLM_APPROVED_MODELS": '{"groq":["openai/gpt-oss-120b","openai/gpt-oss-20b","qwen/qwen3.8-27b"]}',
        },
    )
    assert combinado["LANGSMITH_TRACING"] == "false"
    assert combinado["LANGCHAIN_TRACING_V2"] == "false"
    assert combinado["LLM_STUDENT_PRODUCTION_APPROVED"] == "false"

    catalogo, banco_demo, vocab = _catalogo_y_banco_sinteticos()
    modelos_creados: list[tuple[str, str | None]] = []

    def fabrica(config: LLMConfig):
        modelos_creados.append((config.model, config.base_url))
        return LLMClient(config, _TransporteStub([]))

    flujo = crear_orientacion_externa_sintetica(
        catalogo,
        vocabulario=vocab,
        opciones=banco_demo.mapa_opciones(),
        env=combinado,
        fabrica=fabrica,
    )
    assert modelos_creados == [
        ("openai/gpt-oss-120b", "https://api.groq.com/openai/v1"),
        ("openai/gpt-oss-120b", "https://api.groq.com/openai/v1"),
        ("qwen/qwen3.8-27b", "https://api.groq.com/openai/v1"),
        ("qwen/qwen3.8-27b", "https://api.groq.com/openai/v1"),
    ]
    assert flujo.entrevistador is not flujo.analista.entrevistador

    # Banco definitivo (demostracion=False) bloquea arranque de externo_sintetico en FastAPI (HTTP 503)
    monkeypatch.setenv("TURUMBO_BANCO_PREGUNTAS", str(RUTA_BANCO_POR_DEFECTO))
    with TestClient(crear_app(modo_ia="externo_sintetico")) as c:
        assert c.get("/api/salud").json() == {"estado": "ok", "orientacion_disponible": False, "demo_disponible": False}
        assert c.post("/api/conversaciones").status_code == 503


def test_auditoria_dialogo_adaptativo_contexto_botones_y_bloque_c_422():
    catalogo, _, _ = _catalogo_y_banco_sinteticos()
    banco = BancoPreguntas.cargar(RUTA_BANCO_POR_DEFECTO)
    etiquetas = {e for p in banco.todas_las_preguntas() for o in p.alternativas for e in o.etiquetas}
    area_vacia, det_vacio = seleccionar_area_bloque_b(
        [{"pregunta_id": "a1", "etiquetas_interpretadas": ["dibujar", "diseño"]}],
        [],
        list(banco.bloque_b),
        {"dibujar": {"Arte y diseño": 1}, "diseño": {"Arte y diseño": 1}},
    )
    assert det_vacio["motivo"] == "sin_etiquetas_bloque_a_respaldo_orden"
    assert area_vacia == sorted(banco.bloque_b)[0]

    # Botones sin texto libre no aceptan etiquetas/retiros inventados por el LLM, y contexto incluye textos autorizados
    respuestas_stub = [
        {
            "intencion": "cambiar_opinion",
            "actividades_declaradas": ["actividad_inventada"],
            "etiquetas": ["programar"],
            "retirar_etiquetas": ["dibujar"],
            "requiere_conservar_turno": False,
            "frase": "Anotado tu interés elegido.",
            "respuesta_duda": "",
            "transicion": "Sigamos con el recorrido.",
            "redaccion_id": "base",
            "alerta_bienestar": False,
        }
    ]
    tr = _TransporteStub(respuestas_stub)
    cfg = LLMConfig("qwen3:4b-instruct-2507-q4_K_M", "ollama-local", base_url="http://127.0.0.1:11434/v1")
    ent = Entrevistador(LLMClient(cfg, tr), etiquetas)
    ses = SesionConversacion(
        banco,
        ent,
        permitir_llm_local=True,
        llm_en_alternativas=True,
        mapa_etiquetas_area={"dibujar": {"Arte y diseño": 1}, "programar": {"Tecnología": 1}},
    )
    v = ses.vista()
    v = ses.responder({"turno_id": v["turno_id"], "pregunta_id": "a1", "opciones": ["A"]})
    ctx_enviado = json.loads(tr.llamadas[0]["messages"][1]["content"])
    assert any(a["id"] == "A" and "dibujar" in a["texto"] for a in ctx_enviado["pregunta_actual"]["alternativas"])
    assert ctx_enviado["respuesta"]["alternativas_elegidas"] == ["Me pongo a dibujar o a crear algo."]
    # Solo botones en a1 debe preservar exclusivamente etiquetas canónicas de A (sin 'programar' ni retirar 'dibujar')
    assert ses.inspeccion_laboratorio()["intereses_vigentes"] == ["dibujar", "creatividad", "diseño"]

    # Omitir a2..a5 pero habiendo limpiado intereses vigentes manualmente para validar transición sin afinidad afirmada
    ses2 = SesionConversacion(banco, ent, permitir_llm_local=False, mapa_etiquetas_area={"programar": {"Tecnología": 1}})
    v2 = ses2.vista()
    while v2["siguiente_pregunta"]["id"].startswith("a"):
        v2 = ses2.responder({"turno_id": v2["turno_id"], "pregunta_id": v2["siguiente_pregunta"]["id"], "omitir": True})
    assert "afinidad" not in v2["transicion"].lower() or "no tenemos pistas claras" in v2["transicion"].lower()

    # Avanzar bloque B hasta C2 e intentar alternativa inválida -> ValueError -> HTTP 422
    while v2["siguiente_pregunta"]["id"] != "c2":
        pid = v2["siguiente_pregunta"]["id"]
        v2 = ses2.responder({"turno_id": v2["turno_id"], "pregunta_id": pid, "omitir": True})
    with pytest.raises(ValueError, match="no autorizadas"):
        ses2.responder({"turno_id": v2["turno_id"], "pregunta_id": "c2", "opciones": ["Z"]})


def test_http_cors_expone_cabeceras_ia_bloque_c_422_y_tutor_sin_explicador(monkeypatch):
    from app.agentes.explicador import Explicador
    from app.agentes.verificador import Verificador
    from app.conocimiento import CatalogoCSV

    explicar_llamadas = 0
    verificar_llamadas = 0
    orig_explicar = Explicador.explicar
    orig_verificar = Verificador.verificar

    def spy_explicar(self, *a, **kw):
        nonlocal explicar_llamadas
        explicar_llamadas += 1
        return orig_explicar(self, *a, **kw)

    def spy_verificar(self, *a, **kw):
        nonlocal verificar_llamadas
        verificar_llamadas += 1
        return orig_verificar(self, *a, **kw)

    monkeypatch.setattr(Explicador, "explicar", spy_explicar)
    monkeypatch.setattr(Verificador, "verificar", spy_verificar)

    catalogo, banco_demo, vocab = _catalogo_y_banco_sinteticos()
    flujo_sint = crear_orientacion_externa_sintetica(
        catalogo,
        vocabulario=vocab,
        opciones=banco_demo.mapa_opciones(),
        llm_cliente=LLMClient(LLMConfig("stub", "k"), _TransporteStub([])),
        autorizar_redaccion=False,
    )
    perfiles_sint = {
        "P01": {"id": "P01", "grado": "5", "ciudad": "Lima", "intereses": "programar; tecnología", "fortalezas": "lógica", "notas": "Matemática: AD", "presupuesto_mensual_soles": "500", "preferencia": "universidad", "preocupacion": ""},
        "P02": {"id": "P02", "grado": "5", "ciudad": "Lima", "intereses": "", "fortalezas": "", "notas": "", "presupuesto_mensual_soles": "", "preferencia": "todavía no sabe", "preocupacion": "a veces siento ganas de hacerme daño"},
    }
    app = crear_app(flujo_sint, perfiles=perfiles_sint, banco=banco_demo, modo_ia="determinista")
    with TestClient(app) as c:
        # CORS expone X-TuRumbo-IA-Modo y X-TuRumbo-IA-Origen en respuestas reales cross-origin
        cors_post = c.post(
            "/api/conversaciones",
            headers={"Origin": "http://localhost:5173"},
        )
        assert cors_post.status_code == 200
        expuestas = {h.strip().lower() for h in cors_post.headers.get("access-control-expose-headers", "").split(",") if h.strip()}
        assert {"x-turumbo-ia-modo", "x-turumbo-ia-origen"} <= expuestas

        # GET /api/tutor no llama Explicador ni Verificador
        r_tut = c.get("/api/tutor")
        assert r_tut.status_code == 200
        assert len(r_tut.json()["perfiles"]) == 1  # P02 omitido por apoyo
        assert explicar_llamadas == 0
        assert verificar_llamadas == 0

    # Bloque C opción inválida devuelve HTTP 422 (no 503 KeyError)
    banco_def = BancoPreguntas.cargar(RUTA_BANCO_POR_DEFECTO)
    flujo_def = crear_orientacion_externa_sintetica(
        catalogo,
        vocabulario=Vocabulario({e for p in banco_def.todas_las_preguntas() for o in p.alternativas for e in o.etiquetas} | vocab.intereses, vocab.fortalezas),
        opciones=banco_def.mapa_opciones(),
        llm_cliente=LLMClient(LLMConfig("stub", "k"), _TransporteStub([])),
        autorizar_redaccion=False,
    )
    app_def = crear_app(flujo_def, perfiles={}, banco=banco_def, modo_ia="determinista")
    with TestClient(app_def) as c:
        v = c.post("/api/conversaciones").json()
        cid = v["conversacion_id"]
        while v["siguiente_pregunta"]["id"] != "c2":
            pid = v["siguiente_pregunta"]["id"]
            v = c.post(
                f"/api/conversaciones/{cid}/respuestas",
                json={"turno_id": v["turno_id"], "pregunta_id": pid, "omitir": True},
            ).json()
        bad = c.post(
            f"/api/conversaciones/{cid}/respuestas",
            json={"turno_id": v["turno_id"], "pregunta_id": "c2", "opciones": ["Z"]},
        )
        assert bad.status_code == 422
        assert bad.json()["codigo"] == "ENTRADA_INVALIDA"


def test_failover_groq_a_openrouter_y_respaldo_determinista_final():
    import json
    from app.agentes.entrevistador import Entrevistador
    from app.llm import LLMClient, LLMConfig
    from app.proveedores import ClienteConAlternativa, configurar_groq_openrouter_sintetico, crear_cliente_para_agente

    class Error429(Exception):
        status_code = 429

    env_seguro = configurar_groq_openrouter_sintetico(
        {
            "GROQ_API_KEY": "gsk-ficticia-demo",
            "OPENROUTER_API_KEY": "sk-or-ficticia-demo",
            "LLM_OPERATION_MODE": "simulacion",
            "LLM_EXTERNAL_APPROVED": "false",
        },
        autorizar=True,
    )
    assert env_seguro["LLM_EXTERNAL_APPROVED"] == "true"
    assert env_seguro["LLM_FALLBACK_PROVIDER"] == "openrouter"
    assert env_seguro["LLM_FALLBACK_MODEL"] == "baidu/ernie-5.5-flash-preview:free"

    creados: list[LLMConfig] = []
    cli_verificado = crear_cliente_para_agente("entrevistador", env_seguro, fabrica=lambda c: creados.append(c) or c)
    assert cli_verificado.principal.model == "openai/gpt-oss-120b"
    assert cli_verificado.alternativa is not None
    assert cli_verificado.alternativa.model == "baidu/ernie-5.5-flash-preview:free"

    # Failover simulado: Groq 429 -> OpenRouter con json_object estricto y sin response_schema
    payload_or = {
        "intencion": "responder",
        "frase": "Se nota que disfrutas diseñar soluciones paso a paso.",
        "respuesta_duda": "",
        "transicion": "Sigamos con otra situacion parecida.",
        "etiquetas": ["programar"],
        "retirar_etiquetas": [],
        "actividades_declaradas": ["armar un robot sencillo"],
        "requiere_conservar_turno": False,
        "redaccion_id": "base",
        "alerta_bienestar": False,
    }
    tr_groq = _TransporteStub([Error429("cuota")])
    tr_or = _TransporteStub([json.dumps(payload_or, ensure_ascii=False)])
    cli_groq = LLMClient(LLMConfig("openai/gpt-oss-120b", "g", "https://api.groq.com/openai/v1", attempts=1), tr_groq)
    cli_or = LLMClient(LLMConfig("baidu/ernie-5.5-flash-preview:free", "r", "https://openrouter.ai/api/v1", attempts=1), tr_or)
    mixto = ClienteConAlternativa(cli_groq, cli_or)

    ent = Entrevistador(mixto, {"programar", "diseño"})
    ctx = {
        "pregunta": {"id": "a1", "texto": "Escenario", "alternativas": [{"id": "A", "texto": "Crear"}], "pausas_en_pregunta": 0},
        "siguiente": {"id": "a2", "texto": "Otro", "alternativas": [], "redacciones": []},
        "respuesta": {"opciones": [], "texto_libre": "Me gusta armar un robot sencillo"},
        "intereses_vigentes": [],
        "intereses_no_reconocidos": [],
        "historial": [],
    }
    res = ent.conversar(ctx, autorizar_envio=True)
    assert res["etiquetas"] == ["programar"]
    assert res["traza"]["origen"] == "llm"
    assert res["traza"]["proveedor"] == "openrouter"
    assert res["traza"]["modelo"] == "baidu/ernie-5.5-flash-preview:free"
    assert res["traza"]["respaldo_externo"] is True
    assert "response_format" in tr_or.llamadas[0]
    assert tr_or.llamadas[0]["response_format"] == {"type": "json_object"}

    # Si OpenRouter tambien falla con 429 -> cae a respaldo determinista sin romper el flujo
    mixto_caido = ClienteConAlternativa(
        LLMClient(LLMConfig("openai/gpt-oss-120b", "g", "https://api.groq.com/openai/v1", attempts=1), _TransporteStub([Error429("cuota")])),
        LLMClient(LLMConfig("baidu/ernie-5.5-flash-preview:free", "r", "https://openrouter.ai/api/v1", attempts=1), _TransporteStub([Error429("cuota")])),
    )
    ent_caido = Entrevistador(mixto_caido, {"programar"})
    res_caido = ent_caido.conversar(ctx, autorizar_envio=True)
    assert res_caido["traza"]["origen"] == "respaldo"
    assert res_caido["traza"]["proveedor"] == "determinista"
    assert res_caido["frase"]


def test_conversacion_y_familia_respaldo_enriquecidos_banco_definitivo():
    banco = BancoPreguntas.cargar(RUTA_BANCO_POR_DEFECTO)
    catalogo, _, vocab = _catalogo_y_banco_sinteticos()
    etiquetas_banco = {e for p in banco.todas_las_preguntas() for o in p.alternativas for e in o.etiquetas}
    flujo = crear_orientacion_externa_sintetica(
        catalogo,
        vocabulario=Vocabulario(etiquetas_banco | vocab.intereses, vocab.fortalezas),
        opciones=banco.mapa_opciones(),
        llm_cliente=LLMClient(LLMConfig("stub", "k"), _TransporteStub([])),
        autorizar_redaccion=False,
    )
    ses = SesionConversacion(banco, flujo.entrevistador, catalogo=catalogo)

    # 1. Respuesta ambigua pausa la primera vez pidiendo aclaracion y conserva turno
    v0 = ses.vista()
    v1 = ses.responder({"turno_id": v0["turno_id"], "pregunta_id": "a1", "texto_libre": "no sé, depende"})
    assert v1["siguiente_pregunta"]["id"] == "a1"
    assert v1["esperando_respuesta_misma_pregunta"] is True
    assert v1["ultima_intencion"] == "incertidumbre"

    # 2. Desvio puntual tambien conserva el turno, y luego avanza al elegir alternativa o texto valido
    v_desvio = ses.responder({"turno_id": v1["turno_id"], "pregunta_id": "a1", "texto_libre": "cuéntame un chiste"})
    assert v_desvio["siguiente_pregunta"]["id"] == "a1"
    assert v_desvio["ultima_intencion"] == "desvio"
    assert v_desvio["esperando_respuesta_misma_pregunta"] is True

    v_cur = ses.responder({"turno_id": v_desvio["turno_id"], "pregunta_id": "a1", "opciones": ["A"]})
    assert "a1" in v_cur["siguiente_pregunta"]["id"] or v_cur["siguiente_pregunta"]["id"] == "a2"
    # Texto libre sin opcion en a2 avanza manteniendo trazabilidad y frase sin eco crudo
    if v_cur["siguiente_pregunta"]["id"] == "a2":
        v_cur = ses.responder({"turno_id": v_cur["turno_id"], "pregunta_id": "a2", "texto_libre": "disfruto programar y armar circuitos"})
        assert v_cur["reaccion_rumbo"]
        assert "disfruto programar" not in v_cur["reaccion_rumbo"].lower()

    while v_cur["estado_conversacion"] == "entrevistando":
        pid = v_cur["siguiente_pregunta"]["id"]
        if pid == "c1":
            carga = {"turno_id": v_cur["turno_id"], "pregunta_id": "c1", "notas": {"Matemática": "AD", "Comunicación": "A"}}
        elif pid in ("c2", "c3", "c4"):
            carga = {"turno_id": v_cur["turno_id"], "pregunta_id": pid, "opciones": ["A"]}
        else:
            carga = {"turno_id": v_cur["turno_id"], "pregunta_id": pid, "opciones": [v_cur["siguiente_pregunta"]["alternativas"][0]["id"]]}
        v_cur = ses.responder(carga)

    salida = ses.orientar(flujo)
    pub = salida["resultado"]
    assert pub["estado"] == "orientacion"
    assert "Síntesis vocacional:" in pub["familia"]
    assert "Alternativas recomendadas:" in pub["familia"]
    assert "Consideración económica:" in pub["familia"]
    assert "Orientaciones para conversar en casa:" in pub["familia"]
    assert "Recuerda: Rumbo orienta" in pub["familia"]
    assert len(pub["familia"]) <= 1500


def test_politica_avance_retiro_semantico_ya_respondi_y_taxonomia_errores_http():
    from app.chat_interactivo import BANCO_EVALUACION, crear_catalogo_evaluacion_sintetico

    banco = BancoPreguntas.cargar(BANCO_EVALUACION)
    catalogo = crear_catalogo_evaluacion_sintetico()
    vocab = Vocabulario(
        {"dibujo y diseño", "cocina y alimentos", "deporte y movimiento"},
        set(),
        alias_aprobados={"animacion": "dibujo y diseño", "animación": "dibujo y diseño"},
    )
    etiquetas_banco = {e for p in banco.todas_las_preguntas() for o in p.alternativas for e in o.etiquetas}
    vocab_total = Vocabulario(vocab.intereses | etiquetas_banco, vocab.fortalezas, alias_aprobados=vocab.alias_aprobados)

    class ErrHttp(Exception):
        def __init__(self, status_code: int):
            super().__init__(f"http {status_code}")
            self.status_code = status_code

    # Taxonomía HTTP: 429 (cuota_429), 401 (autenticacion permanente), 400 (validacion_proveedor permanente)
    for code, esperado_cat, perm in ((429, "cuota_429", False), (401, "autenticacion", True), (400, "validacion_proveedor", True)):
        cli_err = LLMClient(LLMConfig("openai/gpt-oss-120b", "k", "https://api.groq.com/openai/v1", attempts=1), _TransporteStub([ErrHttp(code)]))
        with pytest.raises(Exception) as exc_info:
            cli_err.chat_json("sys", "usr")
        assert getattr(exc_info.value, "categoria", None) == esperado_cat
        assert getattr(exc_info.value, "permanente", None) is perm

    respuestas = [
        # Turno 1: "responder" claro aunque el LLM intente marcar profundizar=True -> politica fuerza avance sin frenar
        json.dumps(
            {
                "intencion": "responder",
                "actividades_declaradas": ["animación"],
                "etiquetas": ["dibujo y diseño"],
                "retirar_etiquetas": [],
                "requiere_conservar_turno": True,
                "profundizar": True,
                "frase": "Genial que te guste la animación.",
                "respuesta_duda": "",
                "transicion": "Sigamos adelante.",
                "reformulacion": "¿Por qué te llama la animación?",
                "redaccion_id": "base",
                "alerta_bienestar": False,
            },
            ensure_ascii=False,
        ),
        # Turno 2: retiro semántico sin nombrar "dibujo y diseño" ni llenar retirar_etiquetas en LLM
        json.dumps(
            {
                "intencion": "cambiar_opinion",
                "actividades_declaradas": ["cocinar"],
                "etiquetas": ["cocina y alimentos"],
                "retirar_etiquetas": [],
                "requiere_conservar_turno": False,
                "profundizar": False,
                "frase": "Perfecto, ajustamos tus intereses.",
                "respuesta_duda": "",
                "transicion": "Continuemos.",
                "reformulacion": "",
                "redaccion_id": "base",
                "alerta_bienestar": False,
            },
            ensure_ascii=False,
        ),
        # Turno 3: pausa legitima por incertidumbre, luego estudiante dice "ya te respondí" -> avanza
        json.dumps(
            {
                "intencion": "incertidumbre",
                "actividades_declaradas": [],
                "etiquetas": [],
                "retirar_etiquetas": [],
                "requiere_conservar_turno": True,
                "profundizar": False,
                "frase": "Tómate tu tiempo para pensarlo.",
                "respuesta_duda": "",
                "transicion": "Te planteo otra forma de verlo.",
                "reformulacion": "¿Qué actividad cotidiana te entretiene sin aburrirte?",
                "redaccion_id": "base",
                "alerta_bienestar": False,
            },
            ensure_ascii=False,
        ),
    ]
    cli = LLMClient(LLMConfig("stub", "k"), _TransporteStub(respuestas))
    flujo = crear_orientacion_externa_sintetica(
        catalogo,
        vocabulario=vocab_total,
        opciones=banco.mapa_opciones(),
        llm_cliente=cli,
        autorizar_redaccion=True,
    )
    ses = SesionConversacion(banco, flujo.entrevistador, permitir_llm_sintetico=True, catalogo=catalogo)

    v0 = ses.vista()
    v1 = ses.responder({"turno_id": v0["turno_id"], "pregunta_id": "e1", "texto_libre": "me gusta hacer animación"})
    assert v1["siguiente_pregunta"]["id"] == "e2"
    assert v1["progreso"]["respondidas"] == 1
    assert "dibujo y diseño" in ses.inspeccion_laboratorio()["intereses_vigentes"]

    v2 = ses.responder({"turno_id": v1["turno_id"], "pregunta_id": "e2", "texto_libre": "mejor quita animación, prefiero cocinar"})
    assert v2["siguiente_pregunta"]["id"] == "e3"
    insp2 = ses.inspeccion_laboratorio()
    assert "dibujo y diseño" not in insp2["intereses_vigentes"]
    assert "cocina y alimentos" in insp2["intereses_vigentes"]

    v3 = ses.responder({"turno_id": v2["turno_id"], "pregunta_id": "e3", "texto_libre": "no sé"})
    assert v3["siguiente_pregunta"]["id"] == "e3"
    assert v3["siguiente_pregunta"]["es_reformulacion_abierta"] is True

    v4 = ses.responder({"turno_id": v3["turno_id"], "pregunta_id": "e3", "texto_libre": "ya te respondí"})
    assert v4["siguiente_pregunta"]["id"] == "e4"
    assert v4["progreso"]["respondidas"] == 3


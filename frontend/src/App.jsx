import { useMemo, useState } from "react";
import preguntasData from "./data/preguntas.json";
import {
  cargarDemoPerfil,
  detectarAlertaLocal,
  enviarReaccion,
  solicitarOrientacion,
} from "./services/api";
import Bienvenida from "./pantallas/Bienvenida";
import Pregunta from "./pantallas/Pregunta";
import Cargando from "./pantallas/Cargando";
import Resultados from "./pantallas/Resultados";
import Apoyo from "./pantallas/Apoyo";
import "./styles.css";

const CURSOS_INICIALES = (preguntasData.cursos || []).reduce((acc, curso) => {
  acc[curso] = "A";
  return acc;
}, {});

function crearRespuestasIniciales() {
  return {
    escenarios: [],
    fortalezas: [],
    notas: { ...CURSOS_INICIALES },
    grado: "5",
    ciudad: "Lima",
    se_mudaria: false,
    presupuesto_rango: (preguntasData.presupuestos || [])[0] || "No definido",
    preferencia: (preguntasData.preferencias || [])[0] || "Aún explorando opciones",
    preocupacion: (preguntasData.preocupaciones || [])[0] || "No tenerlo claro todavía",
    carrera_esperada_familia: null,
    carrera_en_mente: null,
  };
}

function recalcularConteo(escenariosRespuestas) {
  const conteo = {};
  const escenariosCatalogo = preguntasData.escenarios || [];

  for (const resp of escenariosRespuestas) {
    const defEsc = escenariosCatalogo.find((e) => e.id === resp.id);
    if (!defEsc) continue;

    const opcionesUnicas = Array.from(new Set(resp.opciones || []));
    for (const opId of opcionesUnicas) {
      const opDef = (defEsc.opciones || []).find((o) => o.id === opId);
      if (opDef && Array.isArray(opDef.tags)) {
        for (const tag of opDef.tags) {
          conteo[tag] = (conteo[tag] || 0) + 1;
        }
      }
    }

    const extrasUnicos = Array.from(new Set(resp.etiquetas_extra || []));
    for (const tagExtra of extrasUnicos) {
      conteo[tagExtra] = (conteo[tagExtra] || 0) + 1;
    }
  }

  return conteo;
}

function elegirSiguienteEscenario(escenariosCatalogo, respondidosIds, conteoActual) {
  const pendientes = escenariosCatalogo.filter((e) => !respondidosIds.includes(e.id));
  if (pendientes.length === 0) return null;

  const tagsFuertes = Object.entries(conteoActual)
    .filter(([, pts]) => pts > 0)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 4)
    .map(([tag]) => tag);

  if (tagsFuertes.length === 0) {
    return pendientes[0];
  }

  let mejorCandidato = pendientes[0];
  let mejorAfinidad = -1;

  for (const esc of pendientes) {
    let afinidad = 0;
    for (const op of esc.opciones || []) {
      for (const t of op.tags || []) {
        if (tagsFuertes.includes(t)) {
          afinidad += conteoActual[t] || 1;
        }
      }
    }
    if (afinidad > mejorAfinidad) {
      mejorAfinidad = afinidad;
      mejorCandidato = esc;
    }
  }

  return mejorCandidato;
}

const PASOS_FIJOS_FINALES = ["fortalezas", "cursos", "realidad", "preocupaciones"];
const TOTAL_ESCENARIOS_A_MOSTRAR = Math.min((preguntasData.escenarios || []).length, 6);

export default function App() {
  const [paso, setPaso] = useState("bienvenida");
  const [historialPasos, setHistorialPasos] = useState(["bienvenida"]);
  const [ordenEscenarios, setOrdenEscenarios] = useState([]);
  const [pasoAnteriorAntesApoyo, setPasoAnteriorAntesApoyo] = useState("bienvenida");
  const [respuestas, setRespuestas] = useState(() => crearRespuestasIniciales());
  const [resultado, setResultado] = useState(null);
  const [cargando, setCargando] = useState(false);

  const conteo = useMemo(
    () => recalcularConteo(respuestas.escenarios),
    [respuestas.escenarios]
  );

  const totalPasosEntrevista = TOTAL_ESCENARIOS_A_MOSTRAR + PASOS_FIJOS_FINALES.length;

  const navegarA = (nuevoPaso) => {
    setPaso(nuevoPaso);
    setHistorialPasos((prev) => [...prev, nuevoPaso]);
  };

  const handleAtras = () => {
    if (historialPasos.length <= 1) {
      setPaso("bienvenida");
      return;
    }
    const copia = historialPasos.slice(0, -1);
    const anterior = copia[copia.length - 1] || "bienvenida";
    setHistorialPasos(copia);
    setPaso(anterior);
  };

  const irAPantallaApoyo = () => {
    setPasoAnteriorAntesApoyo(paso === "apoyo" ? "bienvenida" : paso);
    setPaso("apoyo");
  };

  const iniciarEntrevista = () => {
    const primero = (preguntasData.escenarios || [])[0];
    const inicial = primero ? [primero.id] : [];
    setRespuestas(crearRespuestasIniciales());
    setOrdenEscenarios(inicial);
    setHistorialPasos(primero ? ["bienvenida", `esc_${primero.id}`] : ["bienvenida", "fortalezas"]);
    setPaso(primero ? `esc_${primero.id}` : "fortalezas");
  };

  const avanzarTrasEscenario = (conteoActualizado) => {
    if (ordenEscenarios.length < TOTAL_ESCENARIOS_A_MOSTRAR) {
      const siguienteEsc = elegirSiguienteEscenario(
        preguntasData.escenarios || [],
        ordenEscenarios,
        conteoActualizado
      );
      if (siguienteEsc) {
        setOrdenEscenarios((prev) => [...prev, siguienteEsc.id]);
        navegarA(`esc_${siguienteEsc.id}`);
        return;
      }
    }
    navegarA("fortalezas");
  };

  const ejecutarOrientacion = async (payloadRespuestas) => {
    setPaso("cargando");
    setCargando(true);
    try {
      const data = await solicitarOrientacion(payloadRespuestas);
      setResultado(data);
      setPaso("resultados");
    } finally {
      setCargando(false);
    }
  };

  const handleDemo = async (perfilId) => {
    setPaso("cargando");
    setCargando(true);
    try {
      const data = await cargarDemoPerfil(perfilId);
      setResultado(data);
      setPaso("resultados");
    } finally {
      setCargando(false);
    }
  };

  const handleGuardarEscenario = (nuevaRespEscenario, avanzar = false) => {
    const otros = respuestas.escenarios.filter((e) => e.id !== nuevaRespEscenario.id);
    const actualizadaLista = [...otros, nuevaRespEscenario];
    const nuevoConteo = recalcularConteo(actualizadaLista);

    setRespuestas((prev) => ({
      ...prev,
      escenarios: actualizadaLista,
    }));

    if (avanzar) {
      avanzarTrasEscenario(nuevoConteo);
    }
  };

  const handleReaccionLibre = async (preguntaId, textoLibre, respActual) => {
    if (detectarAlertaLocal(textoLibre)) {
      irAPantallaApoyo();
      return;
    }

    const res = await enviarReaccion(preguntaId, textoLibre);
    if (res?.alerta_bienestar) {
      irAPantallaApoyo();
      return;
    }

    const etiquetasCombinadas = Array.from(
      new Set([...(respActual.etiquetas_extra || []), ...(res.etiquetas || [])])
    );

    setRespuestas((prev) => {
      const otros = prev.escenarios.filter((e) => e.id !== preguntaId);
      return {
        ...prev,
        escenarios: [
          ...otros,
          {
            ...respActual,
            texto_libre: textoLibre,
            etiquetas_extra: etiquetasCombinadas,
            frase_reaccion: res.frase || "¡Buen aporte! Lo sumo a tu perfil.",
          },
        ],
      };
    });
  };

  const handleGuardarFortalezas = (fortalezas, avanzar = false) => {
    setRespuestas((prev) => ({ ...prev, fortalezas }));
    if (avanzar) navegarA("cursos");
  };

  const handleGuardarNotas = (notas, avanzar = false) => {
    setRespuestas((prev) => ({ ...prev, notas }));
    if (avanzar) navegarA("realidad");
  };

  const handleGuardarRealidad = (actualizadas, avanzar = false) => {
    setRespuestas(actualizadas);
    if (avanzar) navegarA("preocupaciones");
  };

  const handleGuardarPreocupacion = async (preocupacion, avanzar = false) => {
    const payload = {
      ...respuestas,
      preocupacion: preocupacion || respuestas.preocupacion,
    };
    setRespuestas(payload);
    if (avanzar) {
      await ejecutarOrientacion(payload);
    }
  };

  const handleReiniciar = () => {
    setRespuestas(crearRespuestasIniciales());
    setOrdenEscenarios([]);
    setHistorialPasos(["bienvenida"]);
    setResultado(null);
    setPaso("bienvenida");
  };

  let escenarioActual = null;
  let tipoPaso = null;
  let numeroPasoVisible = 1;

  if (paso.startsWith("esc_")) {
    const escId = paso.replace("esc_", "");
    escenarioActual = (preguntasData.escenarios || []).find((e) => e.id === escId) || null;
    tipoPaso = "escenario";
    const idxOrden = ordenEscenarios.indexOf(escId);
    numeroPasoVisible = idxOrden >= 0 ? idxOrden + 1 : 1;
  } else if (PASOS_FIJOS_FINALES.includes(paso)) {
    tipoPaso = paso;
    numeroPasoVisible =
      TOTAL_ESCENARIOS_A_MOSTRAR + PASOS_FIJOS_FINALES.indexOf(paso) + 1;
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <button type="button" className="marca-btn" onClick={handleReiniciar}>
          TuRumbo
        </button>
        <button type="button" className="enlace-apoyo" onClick={irAPantallaApoyo}>
          Apoyo (Línea 113)
        </button>
      </header>

      {paso === "bienvenida" && (
        <Bienvenida
          onIniciar={iniciarEntrevista}
          onDemo={handleDemo}
          cargandoDemo={cargando}
        />
      )}

      {tipoPaso && (
        <Pregunta
          tipoPaso={tipoPaso}
          escenario={escenarioActual}
          numeroPaso={Math.min(numeroPasoVisible, totalPasosEntrevista)}
          totalPasos={totalPasosEntrevista}
          conteo={conteo}
          respuestas={respuestas}
          onGuardarEscenario={handleGuardarEscenario}
          onReaccionLibre={handleReaccionLibre}
          onGuardarFortalezas={handleGuardarFortalezas}
          onGuardarNotas={handleGuardarNotas}
          onGuardarRealidad={handleGuardarRealidad}
          onGuardarPreocupacion={handleGuardarPreocupacion}
          onAtras={handleAtras}
          catalogo={preguntasData}
        />
      )}

      {paso === "cargando" && <Cargando />}

      {paso === "resultados" && (
        <Resultados datos={resultado} onReiniciar={handleReiniciar} />
      )}

      {paso === "apoyo" && (
        <Apoyo onVolver={() => setPaso(pasoAnteriorAntesApoyo || "bienvenida")} />
      )}
    </main>
  );
}
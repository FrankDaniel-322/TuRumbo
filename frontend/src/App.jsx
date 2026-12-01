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

function obtenerPresupuestoInicial() {
  const primero = (preguntasData.presupuesto || preguntasData.presupuestos || [])[0];
  if (typeof primero === "string") return primero;
  return primero?.id || "0-300";
}

function crearRespuestasIniciales() {
  return {
    escenarios: [],
    fortalezas: [],
    notas: { ...CURSOS_INICIALES },
    grado: "5",
    ciudad: "Lima",
    se_mudaria: false,
    presupuesto_rango: obtenerPresupuestoInicial(),
    preferencia: (preguntasData.preferencias || [])[0] || "todavía no sabe",
    preocupacion: (preguntasData.preocupaciones || [])[0] || "que sea muy caro",
    carrera_esperada_familia: null,
    carrera_en_mente: null,
  };
}

function actualizarListaEscenarios(listaActual, nuevaRespEscenario) {
  const existe = listaActual.some((e) => e.id === nuevaRespEscenario.id);
  if (existe) {
    return listaActual.map((e) =>
      e.id === nuevaRespEscenario.id ? nuevaRespEscenario : e
    );
  }
  return [...listaActual, nuevaRespEscenario];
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
  const [resultadoSeq, setResultadoSeq] = useState(0);
  const [cargando, setCargando] = useState(false);

  const conteo = useMemo(
    () => recalcularConteo(respuestas.escenarios),
    [respuestas.escenarios]
  );

  const totalPasosEntrevista = TOTAL_ESCENARIOS_A_MOSTRAR + PASOS_FIJOS_FINALES.length;

  const navegarA = (nuevoPaso) => {
    setPaso(nuevoPaso);
    setHistorialPasos((prev) =>
      prev[prev.length - 1] === nuevoPaso ? prev : [...prev, nuevoPaso]
    );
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

  const avanzarTrasEscenario = (escenarioActualId, conteoActualizado) => {
    const idxActual = ordenEscenarios.indexOf(escenarioActualId);
    if (idxActual >= 0 && idxActual + 1 < ordenEscenarios.length) {
      navegarA(`esc_${ordenEscenarios[idxActual + 1]}`);
      return;
    }

    if (ordenEscenarios.length < TOTAL_ESCENARIOS_A_MOSTRAR) {
      const siguienteEsc = elegirSiguienteEscenario(
        preguntasData.escenarios || [],
        ordenEscenarios,
        conteoActualizado
      );
      if (siguienteEsc) {
        setOrdenEscenarios((prev) =>
          prev.includes(siguienteEsc.id) ? prev : [...prev, siguienteEsc.id]
        );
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
      const payloadLimpio = {
        ...payloadRespuestas,
        escenarios: (payloadRespuestas.escenarios || []).map(
          ({ id, opciones, texto_libre, etiquetas_extra }) => ({
            id,
            opciones: opciones || [],
            texto_libre: texto_libre?.trim() ? texto_libre.trim() : null,
            etiquetas_extra: etiquetas_extra || [],
          })
        ),
      };
      const data = await solicitarOrientacion(payloadLimpio);
      setResultado(data);
      setResultadoSeq((n) => n + 1);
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
      setResultadoSeq((n) => n + 1);
      setPaso("resultados");
    } finally {
      setCargando(false);
    }
  };

  const handleGuardarEscenario = async (nuevaRespEscenario, avanzar = false) => {
    let respFinal = nuevaRespEscenario;

    if (avanzar) {
      const textoLimpio = (nuevaRespEscenario.texto_libre || "").trim();
      if (textoLimpio) {
        if (detectarAlertaLocal(textoLimpio)) {
          irAPantallaApoyo();
          return;
        }
        if (textoLimpio !== (nuevaRespEscenario.texto_reaccionado || "")) {
          const res = await enviarReaccion(nuevaRespEscenario.id, textoLimpio);
          if (res?.alerta_bienestar) {
            irAPantallaApoyo();
            return;
          }
          respFinal = {
            ...nuevaRespEscenario,
            texto_libre: textoLimpio,
            texto_reaccionado: textoLimpio,
            etiquetas_extra: Array.from(new Set(res?.etiquetas || [])),
            frase_reaccion: res?.frase || "¡Buen aporte! Lo sumo a tu perfil.",
          };
        }
      }
    }

    const actualizadaLista = actualizarListaEscenarios(respuestas.escenarios, respFinal);

    setRespuestas((prev) => ({
      ...prev,
      escenarios: actualizarListaEscenarios(prev.escenarios, respFinal),
    }));

    if (avanzar) {
      const nuevoConteo = recalcularConteo(actualizadaLista);
      avanzarTrasEscenario(respFinal.id, nuevoConteo);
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

    const etiquetasNuevas = Array.from(new Set(res?.etiquetas || []));

    setRespuestas((prev) => ({
      ...prev,
      escenarios: actualizarListaEscenarios(prev.escenarios, {
        ...respActual,
        texto_libre: textoLibre,
        texto_reaccionado: textoLibre,
        etiquetas_extra: etiquetasNuevas,
        frase_reaccion: res?.frase || "¡Buen aporte! Lo sumo a tu perfil.",
      }),
    }));
  };

  const handleGuardarFortalezas = (fortalezas, avanzar = false) => {
    setRespuestas((prev) => ({ ...prev, fortalezas }));
    if (avanzar) navegarA("cursos");
  };

  const handleGuardarNotas = (notas, avanzar = false) => {
    setRespuestas((prev) => ({ ...prev, notas }));
    if (avanzar) navegarA("realidad");
  };

  const handleGuardarRealidad = (camposRealidad, avanzar = false) => {
    setRespuestas((prev) => ({ ...prev, ...camposRealidad }));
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
          key={paso}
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
        <Resultados
          key={resultadoSeq}
          datos={resultado}
          onReiniciar={handleReiniciar}
        />
      )}

      {paso === "apoyo" && (
        <Apoyo onVolver={() => setPaso(pasoAnteriorAntesApoyo || "bienvenida")} />
      )}
    </main>
  );
}

import { useRef, useState } from "react";
import preguntasData from "./data/preguntas.json";
import {
  cargarDemoPerfil,
  continuarAclaracion,
  continuarAclaracionConversacion,
  detectarAlertaLocal,
  enviarReaccion,
  iniciarConversacion,
  obtenerEstadoConversacion,
  OFRECER_ACLARACION,
  obtenerSimulacionLocal,
  orientarConversacion,
  responderTurnoConversacion,
  solicitarOrientacion,
  USA_MOCKS,
} from "./services/api";
import { calcularTendenciaMascota } from "./utils/mascota";
import Bienvenida from "./pantallas/Bienvenida";
import Pregunta from "./pantallas/Pregunta";
import Cargando from "./pantallas/Cargando";
import Resultados from "./pantallas/Resultados";
import Tutor from "./pantallas/Tutor";
import Apoyo from "./pantallas/Apoyo";
import "./styles.css";

function obtenerPresupuestoInicial() {
  const primero = (preguntasData.presupuesto || preguntasData.presupuestos || [])[0];
  if (typeof primero === "string") return primero;
  return primero?.id || "0-300";
}

function crearRespuestasIniciales() {
  return {
    escenarios: [],
    fortalezas: [],
    notas: {},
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

function esModoConversacionV1(data) {
  return (
    data?.modo === "v1" ||
    data?.modo_conversacion === "v1" ||
    data?.estado_conversacion === "v1" ||
    data?.conversacion_adaptativa === false
  );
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
const CONVERSACION_STORAGE_KEY = "turumbo_conversacion_id";

function crearConversacionFrontend(data, conversacionId) {
  return {
    id: conversacionId,
    turno_id: data.turno_id,
    pregunta: data.siguiente_pregunta,
    progreso: data.progreso || { respondidas: 0, total: 1 },
    banco: data.banco || null,
    historial: [],
    reaccion_rumbo: data.reaccion_rumbo || "",
    duda_resuelta: data.duda_resuelta || "",
    transicion: data.transicion || "",
    atuendo: data.atuendo ?? null,
    pose: data.pose ?? null,
    vistaIndice: null,
  };
}

export default function App() {
  const [paso, setPasoInterno] = useState("bienvenida");
  const [progresoNavegacionId, setProgresoNavegacionId] = useState(0);
  const [historialPasos, setHistorialPasos] = useState(["bienvenida"]);
  const [ordenEscenarios, setOrdenEscenarios] = useState([]);
  const [pasoAnteriorAntesApoyo, setPasoAnteriorAntesApoyo] = useState("bienvenida");
  const [mensajeApoyo, setMensajeApoyo] = useState("");
  const [respuestas, setRespuestas] = useState(() => crearRespuestasIniciales());
  const [resultado, setResultado] = useState(null);
  const [resultadoSeq, setResultadoSeq] = useState(0);
  const [cargando, setCargando] = useState(false);
  const [tipoCarga, setTipoCarga] = useState(null);
  const [estadoCargaTurno, setEstadoCargaTurno] = useState(null);
  const [errorOrientacion, setErrorOrientacion] = useState(null);
  const [ultimaPeticion, setUltimaPeticion] = useState(null);
  const [conversacion, setConversacion] = useState(null);
  const [conversacionGuardada, setConversacionGuardada] = useState(
    () => window.localStorage.getItem(CONVERSACION_STORAGE_KEY)
  );
  const [mensajeSesionExpirada, setMensajeSesionExpirada] = useState("");
  const operacionesUiRef = useRef(new Set());

  const adquirirOperacion = (clave) => {
    if (operacionesUiRef.current.has(clave)) return false;
    operacionesUiRef.current.add(clave);
    return true;
  };
  const liberarOperacion = (clave) => operacionesUiRef.current.delete(clave);

  const totalPasosEntrevista = TOTAL_ESCENARIOS_A_MOSTRAR + PASOS_FIJOS_FINALES.length;

  const dispararProgresoNavegacion = () => {
    setProgresoNavegacionId((actual) => actual + 1);
  };

  const setPaso = (nuevoPaso) => {
    setPasoInterno(nuevoPaso);
    dispararProgresoNavegacion();
  };

  const manejarSesionExpirada = () => {
    window.localStorage.removeItem(CONVERSACION_STORAGE_KEY);
    setConversacionGuardada(null);
    setMensajeSesionExpirada(
      "La sesión anterior expiró. Puedes iniciar una nueva conversación."
    );
    setConversacion(null);
    setResultado(null);
    setErrorOrientacion(null);
    setUltimaPeticion(null);
    setHistorialPasos(["bienvenida"]);
    setPaso("bienvenida");
  };

  const navegarA = (nuevoPaso) => {
    setPaso(nuevoPaso);
    setHistorialPasos((prev) =>
      prev[prev.length - 1] === nuevoPaso ? prev : [...prev, nuevoPaso]
    );
  };

  const handleAtras = () => {
    if (paso === "conversacion" && conversacion) {
      if (conversacion.vistaIndice != null && conversacion.vistaIndice > 0) {
        dispararProgresoNavegacion();
        setConversacion((actual) => ({
          ...actual,
          vistaIndice: actual.vistaIndice - 1,
        }));
        return;
      }
      if (conversacion.vistaIndice == null && conversacion.historial.length > 0) {
        dispararProgresoNavegacion();
        setConversacion((actual) => ({
          ...actual,
          vistaIndice: actual.historial.length - 1,
        }));
        return;
      }
    }
    if (historialPasos.length <= 1) {
      setPaso("bienvenida");
      return;
    }
    const copia = historialPasos.slice(0, -1);
    const anterior = copia[copia.length - 1] || "bienvenida";
    setHistorialPasos(copia);
    setPaso(anterior);
  };

  const handleAvanzarHistorialConversacion = () => {
    if (!conversacion || conversacion.vistaIndice == null) return;
    dispararProgresoNavegacion();
    setConversacion((actual) => ({
      ...actual,
      vistaIndice:
        actual.vistaIndice >= actual.historial.length - 1
          ? null
          : actual.vistaIndice + 1,
    }));
  };

  const irAPantallaApoyo = (mensaje = "", alertaSeguridad = true) => {
    setMensajeApoyo(mensaje);
    setPasoAnteriorAntesApoyo(
      alertaSeguridad ||
        paso === "apoyo" ||
        paso === "cargando" ||
        paso === "error_api"
        ? "bienvenida"
        : paso
    );
    if (alertaSeguridad) {
      setConversacion(null);
      setResultado(null);
      setRespuestas(crearRespuestasIniciales());
      setOrdenEscenarios([]);
      setHistorialPasos(["bienvenida"]);
      setUltimaPeticion(null);
      setErrorOrientacion(null);
    }
    setPaso("apoyo");
  };

  const iniciarEntrevista = async () => {
    if (!adquirirOperacion("solicitud")) return;
    window.localStorage.removeItem(CONVERSACION_STORAGE_KEY);
    setConversacionGuardada(null);
    setMensajeSesionExpirada("");
    setCargando(true);
    setTipoCarga("iniciando");
    setPaso("cargando");
    setConversacion(null);
    setErrorOrientacion(null);
    setUltimaPeticion(null);
    setRespuestas(crearRespuestasIniciales());
    try {
      const data = await iniciarConversacion();
      const conversacionId = data?.conversacion_id || data?.id;
      if (esModoConversacionV1(data)) {
        throw new Error("El servidor devolvió un flujo de conversación incompatible.");
      }
      if (data?.estado === "apoyo" || data?.estado_conversacion === "apoyo") {
        irAPantallaApoyo(data.mensaje || "");
        return;
      }
      if (!conversacionId || !data?.siguiente_pregunta) {
        throw new Error("El servidor no devolvió un turno inicial válido.");
      }
      window.localStorage.setItem(CONVERSACION_STORAGE_KEY, conversacionId);
      setConversacionGuardada(conversacionId);
      setConversacion(crearConversacionFrontend(data, conversacionId));
      setOrdenEscenarios([]);
      setHistorialPasos(["bienvenida", "conversacion"]);
      setPaso("conversacion");
    } catch (error) {
      setErrorOrientacion({
        tipo: "conversacion",
        tipoError: error?.tipoError,
        mensaje:
          error?.message || "No se pudo iniciar la conversación con Rumbo.",
      });
      setPaso("error_api");
    } finally {
      setCargando(false);
      setTipoCarga(null);
      liberarOperacion("solicitud");
    }
  };

  const continuarConversacionGuardada = async () => {
    const conversacionId = conversacionGuardada;
    if (!conversacionId || !adquirirOperacion("solicitud")) return;

    setMensajeSesionExpirada("");
    setCargando(true);
    setTipoCarga("continuando");
    setPaso("cargando");
    setConversacion(null);
    setErrorOrientacion(null);
    setUltimaPeticion({ tipo: "conversacion", conversacionId });
    try {
      const estado = await obtenerEstadoConversacion(conversacionId);
      if (esModoConversacionV1(estado)) {
        throw new Error("El servidor devolvió un flujo de conversación incompatible.");
      }

      switch (estado?.estado_conversacion) {
        case "entrevistando":
          if (!estado.siguiente_pregunta || !estado.turno_id) {
            throw new Error("La sesión no devolvió una pregunta activa válida.");
          }
          setConversacion(crearConversacionFrontend(estado, conversacionId));
          setHistorialPasos(["bienvenida", "conversacion"]);
          setPaso("conversacion");
          break;
        case "lista_para_orientar":
          setTipoCarga("orientando");
          try {
            await cargarOrientacionConversacion(conversacionId, estado.banco);
          } catch (error) {
            error.operacion = "orientar_conversacion";
            throw error;
          }
          break;
        case "aclarando":
          if (!estado.resultado || typeof estado.resultado !== "object") {
            throw new Error("La sesión no devolvió los resultados de la orientación.");
          }
          setResultado({
            ...estado.resultado,
            aclaracion: estado.aclaracion,
            conversacion_id: conversacionId,
            es_simulacion:
              USA_MOCKS || estado.resultado.origen_mock === true,
            es_banco_demo: estado.banco?.demostracion === true,
          });
          setConversacion(null);
          setResultadoSeq((numero) => numero + 1);
          setPaso("resultados");
          break;
        case "finalizada":
          if (estado.resultado?.estado === "apoyo") {
            irAPantallaApoyo(
              estado.resultado.mensaje || estado.mensaje || "",
              false
            );
            break;
          }
          if (!estado.resultado || typeof estado.resultado !== "object") {
            throw new Error("La sesión no devolvió los resultados de la orientación.");
          }
          setResultado({
            ...estado.resultado,
            conversacion_id: conversacionId,
            es_simulacion:
              USA_MOCKS || estado.resultado.origen_mock === true,
            es_banco_demo: estado.banco?.demostracion === true,
          });
          setConversacion(null);
          setResultadoSeq((numero) => numero + 1);
          setPaso("resultados");
          break;
        case "apoyo":
          irAPantallaApoyo(
            estado.resultado?.mensaje || estado.mensaje || "",
            false
          );
          break;
        default:
          throw new Error("El servidor devolvió un estado de conversación desconocido.");
      }
    } catch (error) {
      if (error?.status === 410) {
        manejarSesionExpirada();
      } else {
        setErrorOrientacion({
          tipo: error?.operacion || "conversacion",
          conversacionId,
          tipoError: error?.tipoError,
          mensaje:
            error?.message || "No se pudo recuperar la conversación guardada.",
        });
        setPaso("error_api");
      }
    } finally {
      setCargando(false);
      setTipoCarga(null);
      liberarOperacion("solicitud");
    }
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
    if (!adquirirOperacion("solicitud")) return;
    setErrorOrientacion(null);
    setPaso("cargando");
    setCargando(true);
    setTipoCarga("orientando");
    try {
      const payloadLimpio = {
        escenarios: (payloadRespuestas.escenarios || []).map(
          ({ id, opciones, texto_libre, etiquetas_extra }) => ({
            id,
            opciones: opciones || [],
            texto_libre: texto_libre?.trim() ? texto_libre.trim() : null,
            etiquetas_extra: etiquetas_extra || [],
          })
        ),
        fortalezas: payloadRespuestas.fortalezas || [],
        notas: payloadRespuestas.notas || {},
        grado: payloadRespuestas.grado,
        presupuesto_rango: payloadRespuestas.presupuesto_rango,
        preferencia: payloadRespuestas.preferencia,
        ciudad: payloadRespuestas.ciudad,
        preocupacion: payloadRespuestas.preocupacion,
      };
      setUltimaPeticion({ tipo: "orientar", payload: payloadLimpio });
      const data = await solicitarOrientacion(payloadLimpio, {
        ofrecerAclaracion: OFRECER_ACLARACION,
      });
      if (data?.estado === "apoyo" || data?.alerta_bienestar === true) {
        irAPantallaApoyo(data.mensaje || data.frase || "");
        return;
      }
      setResultado({ ...data, es_simulacion: Boolean(data?.es_simulacion) });
      setResultadoSeq((n) => n + 1);
      setPaso("resultados");
    } catch (err) {
      setErrorOrientacion({
        tipo: "orientar",
        tipoError: err?.tipoError,
        mensaje:
          err?.message || "No se pudo obtener la orientación desde el servidor.",
        payload: payloadRespuestas,
      });
      setPaso("error_api");
    } finally {
      setCargando(false);
      setTipoCarga(null);
      liberarOperacion("solicitud");
    }
  };

  const handleDemo = async (perfilId) => {
    if (!adquirirOperacion("solicitud")) return;
    setErrorOrientacion(null);
    setUltimaPeticion({ tipo: "demo", perfilId });
    setPaso("cargando");
    setCargando(true);
    setTipoCarga("demo");
    try {
      const data = await cargarDemoPerfil(perfilId);
      if (data?.estado === "apoyo" || data?.alerta_bienestar === true) {
        irAPantallaApoyo(data.mensaje || data.frase || "");
        return;
      }
      setResultado({ ...data, es_simulacion: Boolean(data?.es_simulacion) });
      setResultadoSeq((n) => n + 1);
      setPaso("resultados");
    } catch (err) {
      setErrorOrientacion({
        tipo: "demo",
        tipoError: err?.tipoError,
        mensaje:
          err?.message || `No se pudo cargar el perfil demo ${perfilId}.`,
        perfilId,
      });
      setPaso("error_api");
    } finally {
      setCargando(false);
      setTipoCarga(null);
      liberarOperacion("solicitud");
    }
  };

  const cargarOrientacionConversacion = async (conversacionId, banco = null) => {
    setUltimaPeticion({
      tipo: "orientar_conversacion",
      conversacionId,
      banco,
    });
    setEstadoCargaTurno("orientando");
    try {
      const data = await orientarConversacion(conversacionId);
      if (data?.estado === "apoyo") {
        irAPantallaApoyo(data.mensaje || data.reaccion_rumbo || "", false);
        return;
      }
      if (data?.estado === "error") {
        const error = new Error(data.mensaje || "No se pudo completar la orientación.");
        error.code = data.codigo;
        throw error;
      }
      if (!Array.isArray(data?.caminos) || data.caminos.length === 0) {
        throw new Error("El servidor no devolvió recomendaciones verificadas.");
      }
      setResultado({
        ...data,
        conversacion_id: conversacionId,
        es_simulacion: USA_MOCKS || data.origen_mock === true,
        es_banco_demo: banco?.demostracion === true || data.banco?.demostracion === true,
      });
      setResultadoSeq((numero) => numero + 1);
      setConversacion(null);
      setPaso("resultados");
    } finally {
      setEstadoCargaTurno(null);
    }
  };

  const sincronizarConversacion = async (conversacionId, banco = null) => {
    const estado = await obtenerEstadoConversacion(conversacionId);
    if (estado?.estado_conversacion === "apoyo") {
      irAPantallaApoyo(estado.mensaje || estado.reaccion_rumbo || "", false);
      return;
    }
    if (estado?.estado_conversacion === "lista_para_orientar") {
      try {
        await cargarOrientacionConversacion(
          conversacionId,
          estado.banco || banco
        );
      } catch (error) {
        error.operacion = "orientar_conversacion";
        throw error;
      }
      return;
    }
    if (!estado?.siguiente_pregunta) {
      throw new Error("La sesión no tiene un turno activo para sincronizar.");
    }
    setConversacion((actual) => ({
      ...actual,
      id: conversacionId,
      turno_id: estado.turno_id,
      pregunta: estado.siguiente_pregunta,
      progreso: estado.progreso || actual.progreso,
      banco: estado.banco || actual.banco || banco,
      reaccion_rumbo: estado.reaccion_rumbo || "",
      duda_resuelta: estado.duda_resuelta || "",
      transicion: estado.transicion || "",
      vistaIndice: null,
    }));
    setErrorOrientacion(null);
    setPaso("conversacion");
  };

  const handleReintentarUltima = async () => {
    if (!adquirirOperacion("reintentar")) return;
    const origen = errorOrientacion || ultimaPeticion;
    try {
      if (!origen) return;
      if (origen.tipo === "demo" && origen.perfilId) {
        await handleDemo(origen.perfilId);
        return;
      }
      if (origen.tipo === "conversacion") {
        if (origen.conversacionId) {
          try {
            await sincronizarConversacion(origen.conversacionId, origen.banco);
          } catch (error) {
            if (error?.status === 410) {
              manejarSesionExpirada();
              return;
            }
            setErrorOrientacion({
              tipo: error?.operacion || "conversacion",
              conversacionId: origen.conversacionId,
              banco: origen.banco,
              tipoError: error?.tipoError,
              mensaje: error?.message || "No se pudo sincronizar la conversación.",
            });
            setPaso("error_api");
          }
          return;
        }
        await iniciarEntrevista();
        return;
      }
      if (origen.tipo === "orientar_conversacion" && origen.conversacionId) {
        try {
          await cargarOrientacionConversacion(origen.conversacionId, origen.banco);
        } catch (error) {
          if (error?.status === 410) {
            manejarSesionExpirada();
            return;
          }
          setErrorOrientacion({
            tipo: "orientar_conversacion",
            conversacionId: origen.conversacionId,
            banco: origen.banco,
            tipoError: error?.tipoError,
            mensaje: error?.message || "No se pudo completar la orientación.",
          });
          setPaso("error_api");
        }
        return;
      }
      if (origen.payload) {
        await ejecutarOrientacion(origen.payload);
      }
    } finally {
      liberarOperacion("reintentar");
    }
  };

  const handleUsarSimulacion = () => {
    const simulacion = obtenerSimulacionLocal(errorOrientacion?.perfilId || null);
    setErrorOrientacion(null);
    setResultado(simulacion);
    setResultadoSeq((n) => n + 1);
    setPaso("resultados");
  };

  const handleVolverDesdeError = () => {
    const ultimoPaso = historialPasos[historialPasos.length - 1] || "bienvenida";
    setErrorOrientacion(null);
    setPaso(ultimoPaso);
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
          try {
            const res = await enviarReaccion(nuevaRespEscenario.id, textoLimpio);
            if (res?.estado === "apoyo" || res?.alerta_bienestar === true) {
              irAPantallaApoyo(res.mensaje || res.frase || "");
              return;
            }
            respFinal = {
              ...nuevaRespEscenario,
              texto_libre: textoLimpio,
              texto_reaccionado: textoLimpio,
              etiquetas_extra: Array.from(new Set(res?.etiquetas || [])),
              frase_reaccion: res?.frase || "",
              error_reaccion: "",
              atuendo: res?.atuendo ?? null,
              pose: res?.pose ?? null,
            };
          } catch {
            respFinal = {
              ...nuevaRespEscenario,
              texto_libre: textoLimpio,
              texto_reaccionado: "",
              etiquetas_extra: [],
              frase_reaccion: "",
              atuendo: null,
              pose: null,
              error_reaccion: "",
            };
          }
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

    try {
      const res = await enviarReaccion(preguntaId, textoLibre);
      if (res?.estado === "apoyo" || res?.alerta_bienestar === true) {
        irAPantallaApoyo(res.mensaje || res.frase || "");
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
          frase_reaccion: res?.frase || "",
          error_reaccion: "",
          atuendo: res?.atuendo ?? null,
          pose: res?.pose ?? null,
        }),
      }));
    } catch (err) {
      setRespuestas((prev) => ({
        ...prev,
        escenarios: actualizarListaEscenarios(prev.escenarios, {
          ...respActual,
          texto_libre: textoLibre,
          texto_reaccionado: "",
          etiquetas_extra: [],
          frase_reaccion: "",
          atuendo: null,
          pose: null,
          error_reaccion:
            err?.message ||
            "No pudimos conectar con el entrevistador ahora. Tu texto se conserva y puedes reintentar o continuar.",
        }),
      }));
    }
  };

  const handleEnviarTurnoConversacion = async (
    preguntaId,
    opciones,
    textoLibre,
    notas,
    omitir = false
  ) => {
    if (!conversacion || conversacion.vistaIndice != null) return;
    if (detectarAlertaLocal(textoLibre)) {
      irAPantallaApoyo();
      return;
    }
    if (!adquirirOperacion("turno-conversacion")) return;

    let orientando = false;
    setEstadoCargaTurno("turno");
    try {
      const respuesta = await responderTurnoConversacion(conversacion.id, {
        turno_id: conversacion.turno_id,
        pregunta_id: preguntaId,
        opciones,
        texto_libre: textoLibre,
        notas,
        omitir,
      });
      if (esModoConversacionV1(respuesta)) {
        throw new Error("El servidor devolvió un flujo de conversación incompatible.");
      }
      if (
        respuesta?.estado === "apoyo" ||
        respuesta?.estado_conversacion === "apoyo" ||
        respuesta?.alerta_bienestar === true
      ) {
        irAPantallaApoyo(respuesta.mensaje || respuesta.reaccion_rumbo || "");
        return;
      }

      const nombresOpciones = (conversacion.pregunta.alternativas || [])
        .filter((opcion) => opciones.includes(opcion.id))
        .map((opcion) => opcion.texto);
      const textoRespuesta = [
        ...nombresOpciones,
        ...Object.entries(notas || {}).map(([curso, nota]) => `${curso}: ${nota}`),
        ...(textoLibre ? [textoLibre] : []),
        ...(omitir ? ["Omitida"] : []),
      ].join(" · ");
      const turnoHistorial = {
        pregunta_id: preguntaId,
        pregunta: conversacion.pregunta.texto,
        pregunta_data: conversacion.pregunta,
        opciones: [...opciones],
        notas: notas || null,
        texto_libre: textoLibre,
        respuesta: textoRespuesta,
        reaccion_rumbo: respuesta.reaccion_rumbo || "",
        duda_resuelta: respuesta.duda_resuelta || "",
        transicion: respuesta.transicion || "",
      };
      const mismoTurno = respuesta.esperando_respuesta_misma_pregunta === true;
      const entradaRetenida = respuesta.siguiente_pregunta?.entrada_retenida === true;

      if (mismoTurno) {
        if (!entradaRetenida) {
          setRespuestas((anterior) => ({
            ...anterior,
            escenarios: anterior.escenarios.filter((item) => item.id !== preguntaId),
          }));
        }
        setConversacion((actual) => ({
          ...actual,
          historial: [...actual.historial, turnoHistorial],
          turno_id: respuesta.turno_id || actual.turno_id,
          pregunta: respuesta.siguiente_pregunta || actual.pregunta,
          progreso: respuesta.progreso || actual.progreso,
          reaccion_rumbo: respuesta.reaccion_rumbo || "",
          duda_resuelta: respuesta.duda_resuelta || "",
          transicion: respuesta.transicion || "",
          atuendo: respuesta.atuendo ?? actual.atuendo,
          pose: respuesta.pose ?? actual.pose,
          vistaIndice: null,
        }));
        return;
      }

      const historialNuevo = [...conversacion.historial, turnoHistorial];
      if (respuesta.estado_conversacion === "lista_para_orientar") {
        orientando = true;
        setConversacion((actual) => ({
          ...actual,
          historial: historialNuevo,
          progreso: respuesta.progreso || actual.progreso,
          reaccion_rumbo: respuesta.reaccion_rumbo || "",
          transicion: respuesta.transicion || "",
        }));
        await cargarOrientacionConversacion(
          conversacion.id,
          respuesta.banco || conversacion.banco
        );
        return;
      }

      if (!respuesta.siguiente_pregunta) {
        throw new Error(
          "El servidor no indicó el siguiente turno ni que la conversación esté lista para orientar."
        );
      }

      setConversacion((actual) => ({
        ...actual,
        historial: historialNuevo,
        turno_id: respuesta.turno_id || actual.turno_id,
        pregunta: respuesta.siguiente_pregunta,
        progreso: respuesta.progreso || actual.progreso,
        reaccion_rumbo: respuesta.reaccion_rumbo || "",
        duda_resuelta: "",
        transicion: respuesta.transicion || "",
        atuendo: respuesta.atuendo ?? actual.atuendo,
        pose: respuesta.pose ?? actual.pose,
        vistaIndice: null,
      }));
    } catch (error) {
      let errorActual = error;
      if (error?.status === 409 && conversacion) {
        try {
          await sincronizarConversacion(conversacion.id, conversacion.banco);
          return;
        } catch (errorSincronizacion) {
          errorActual = errorSincronizacion;
          orientando = errorSincronizacion?.operacion === "orientar_conversacion";
        }
      }
      if (errorActual?.status === 410) {
        manejarSesionExpirada();
        return;
      }
      setErrorOrientacion({
        tipo: orientando ? "orientar_conversacion" : "conversacion",
        conversacionId: conversacion.id,
        banco: conversacion.banco,
        tipoError: errorActual?.tipoError,
        mensaje:
          errorActual?.message ||
          "No se pudo continuar la conversación. Revisa tu respuesta e inténtalo nuevamente.",
      });
      setPaso("error_api");
    } finally {
      setEstadoCargaTurno(null);
      liberarOperacion("turno-conversacion");
    }
  };

  const handleContinuarAclaracion = async (payload) => {
    if (!adquirirOperacion("aclaracion")) return;
    try {
      if (!resultado?.conversacion_id && !resultado?.continuacion_id) {
        setResultado((anterior) => {
          if (!anterior?.aclaracion) return anterior;
          return {
            ...anterior,
            aclaracion: {
              ...anterior.aclaracion,
              necesita_aclaracion: false,
              pregunta_aclaracion: null,
              opciones_aclaracion: [],
              finalizada: true,
              motivo_fin: payload?.omitir ? "omitida" : "sin_contexto",
            },
          };
        });
        return;
      }
      let data;
      try {
        data = resultado.conversacion_id
          ? await continuarAclaracionConversacion(resultado.conversacion_id, payload)
          : await continuarAclaracion(resultado.continuacion_id, payload);
      } catch (error) {
        if (error?.status === 410 && resultado.conversacion_id) {
          manejarSesionExpirada();
        }
        throw error;
      }
      if (data?.estado === "apoyo") {
        irAPantallaApoyo(data.mensaje || "");
        return;
      }
      if (data?.estado === "error") {
        const error = new Error(data.mensaje || "No se pudo continuar la aclaración.");
        error.code = data.codigo;
        throw error;
      }
      setResultado((anterior) => ({ ...anterior, ...data }));
    } finally {
      liberarOperacion("aclaracion");
    }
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
    operacionesUiRef.current.clear();
    setRespuestas(crearRespuestasIniciales());
    setOrdenEscenarios([]);
    setHistorialPasos(["bienvenida"]);
    setErrorOrientacion(null);
    setUltimaPeticion(null);
    setMensajeApoyo("");
    setResultado(null);
    setConversacion(null);
    setTipoCarga(null);
    setEstadoCargaTurno(null);
    setMensajeSesionExpirada("");
    setPaso("bienvenida");
  };

  let escenarioActual = null;
  let tipoPaso = null;
  let numeroPasoVisible = 1;
  const modoConversacion = paso === "conversacion" && Boolean(conversacion);
  const turnoVista =
    modoConversacion && conversacion.vistaIndice != null
      ? conversacion.historial[conversacion.vistaIndice]
      : null;

  if (paso.startsWith("esc_")) {
    const escId = paso.replace("esc_", "");
    escenarioActual = (preguntasData.escenarios || []).find((e) => e.id === escId) || null;
    tipoPaso = "escenario";
    const idxOrden = ordenEscenarios.indexOf(escId);
    numeroPasoVisible = idxOrden >= 0 ? idxOrden + 1 : 1;
  } else if (modoConversacion) {
    const pregunta = turnoVista?.pregunta_data?.id === conversacion.pregunta?.id
      ? conversacion.pregunta
      : (turnoVista?.pregunta_data || conversacion.pregunta);
    escenarioActual = {
      id: pregunta.id,
      texto: pregunta.texto,
      tipo_respuesta: pregunta.tipo_respuesta,
      cursos: pregunta.cursos || [],
      escala: pregunta.escala || [],
      max: pregunta.tipo_respuesta === "opcion_unica" ? 1 : 2,
      permite_texto_libre: pregunta.permite_texto_libre,
      es_reformulacion_abierta: Boolean(pregunta.es_reformulacion_abierta),
      entrada_retenida: Boolean(pregunta.entrada_retenida),
      opciones: (pregunta.alternativas || []).map((alternativa) => ({
        id: alternativa.id,
        texto: alternativa.texto,
        tags: [],
      })),
    };
    tipoPaso = "escenario";
    numeroPasoVisible = turnoVista
      ? conversacion.vistaIndice + 1
      : (conversacion.progreso?.respondidas || 0) + 1;
  } else if (PASOS_FIJOS_FINALES.includes(paso)) {
    tipoPaso = paso;
    numeroPasoVisible =
      TOTAL_ESCENARIOS_A_MOSTRAR + PASOS_FIJOS_FINALES.indexOf(paso) + 1;
  }

  const indiceEscenarioActual = escenarioActual
    ? ordenEscenarios.indexOf(escenarioActual.id)
    : -1;
  const respuestasMascota = {
    ...respuestas,
    escenarios:
      tipoPaso === "escenario" && indiceEscenarioActual >= 0
        ? respuestas.escenarios.filter(
            (respuesta) =>
              ordenEscenarios.indexOf(respuesta.id) < indiceEscenarioActual
          )
        : respuestas.escenarios,
  };
  const incluirFortalezas = ["cursos", "realidad", "preocupaciones"].includes(
    tipoPaso
  );
  const tendenciaMascota = calcularTendenciaMascota(
    respuestasMascota,
    preguntasData,
    {
      excluirEscenarioId: escenarioActual?.id ?? null,
      incluirFortalezas,
    }
  );
  const respuestaServidor = [...respuestasMascota.escenarios]
    .reverse()
    .find((respuesta) => respuesta.atuendo || respuesta.pose);
  const mascotaEstado = {
    atuendo:
      (modoConversacion && conversacion.atuendo) ||
      respuestaServidor?.atuendo ||
      tendenciaMascota.atuendo,
    pose:
      (modoConversacion && conversacion.pose) ||
      respuestaServidor?.pose ||
      tendenciaMascota.pose,
  };
  const conteoPrevio = recalcularConteo(respuestasMascota.escenarios);
  const etiquetasError = {
    validacion: ["Revisa los datos ingresados", "Hay información que debemos revisar"],
    no_disponible: ["Servicio no disponible", "No pudimos preparar tu orientación"],
    timeout: ["La solicitud tardó demasiado", "No pudimos completar la orientación a tiempo"],
    red: ["Sin conexión con el servidor", "No pudimos conectar con TuRumbo"],
    conflicto: ["Turno actualizado", "Sincronizamos la conversación con el servidor"],
    expirada: ["La sesión expiró", "Inicia una nueva conversación para continuar"],
    configuracion: ["Falta configurar la API", "Revisa VITE_API_BASE_URL o activa el modo de desarrollo"],
  };
  const totalConversacion = Math.max(Number(conversacion?.progreso?.total) || 1, 1);
  const textosError =
    etiquetasError[errorOrientacion?.tipoError] ||
    ["Sin conexión con el servidor", "No pudimos obtener tu orientación en este momento"];

  return (
    <main
      className={`app-shell ${
        paso === "bienvenida"
          ? "app-shell-bienvenida"
          : tipoPaso
            ? "app-shell-preguntas"
            : ""
      }`}
    >
      {progresoNavegacionId > 0 && (
        <div
          key={progresoNavegacionId}
          className="barra-progreso-navegacion"
          aria-hidden="true"
        >
          <span />
        </div>
      )}
      <header className="topbar">
        <button type="button" className="marca-btn" onClick={handleReiniciar}>
          TuRumbo
        </button>
        <button
          type="button"
          className="enlace-tutor"
          onClick={() => setPaso("tutor")}
          disabled={cargando || Boolean(estadoCargaTurno)}
        >
          Panel tutor
        </button>
        <button
          type="button"
          className="enlace-apoyo"
          onClick={() => irAPantallaApoyo("", false)}
        >
          Apoyo (Línea 113)
        </button>
      </header>

      {paso === "bienvenida" && (
        <Bienvenida
          onIniciar={iniciarEntrevista}
          onContinuar={continuarConversacionGuardada}
          onDemo={handleDemo}
          cargandoDemo={cargando}
          puedeContinuar={Boolean(conversacionGuardada)}
          mensajeSesionExpirada={mensajeSesionExpirada}
        />
      )}

      {tipoPaso && (
        <Pregunta
          key={`${paso}-${escenarioActual?.id || ""}-${turnoVista?.pregunta_id || ""}-${estadoCargaTurno || ""}`}
          tipoPaso={tipoPaso}
          escenario={escenarioActual}
          numeroPaso={Math.min(
            numeroPasoVisible,
            modoConversacion
              ? totalConversacion
              : totalPasosEntrevista
          )}
          totalPasos={
            modoConversacion
              ? totalConversacion
              : totalPasosEntrevista
          }
          conteo={conteoPrevio}
          mascotaEstado={mascotaEstado}
          respuestas={respuestas}
          onGuardarEscenario={handleGuardarEscenario}
          onReaccionLibre={handleReaccionLibre}
          onGuardarFortalezas={handleGuardarFortalezas}
          onGuardarNotas={handleGuardarNotas}
          onGuardarRealidad={handleGuardarRealidad}
          onGuardarPreocupacion={handleGuardarPreocupacion}
          modoConversacion={modoConversacion}
          conversacion={
            modoConversacion
              ? {
                  ...conversacion,
                  historial: conversacion.historial,
                  turnoVista,
                }
              : null
          }
          onEnviarTurno={handleEnviarTurnoConversacion}
          estadoCargaTurno={estadoCargaTurno}
          onAvanzarHistorial={handleAvanzarHistorialConversacion}
          onAtras={handleAtras}
          catalogo={preguntasData}
        />
      )}

      {paso === "cargando" && <Cargando tipo={tipoCarga} />}

      {paso === "tutor" && (
        <Tutor onVolver={() => setPaso("bienvenida")} />
      )}

      {paso === "error_api" && errorOrientacion && (
        <section className="pantalla error-api-card" role="alert">
          <span className="etiqueta-alerta">{textosError[0]}</span>
          <h2>{textosError[1]}</h2>
          <p className="subtitulo">{errorOrientacion.mensaje}</p>
          <p className="instruccion">
            {USA_MOCKS
              ? "Puedes volver a intentarlo o abrir un ejemplo simulado offline, claramente marcado como simulación."
              : "Puedes volver a intentarlo o regresar a tu respuesta para revisarla."}
          </p>
          <div className="acciones-principales">
            <button
              type="button"
              className="btn btn-primario"
              onClick={handleReintentarUltima}
            >
              {errorOrientacion.tipoError === "expirada"
                ? "Iniciar una nueva conversación"
                : "Reintentar"}
            </button>
            {USA_MOCKS && (
              <button
                type="button"
                className="btn btn-secundario"
                onClick={handleUsarSimulacion}
              >
                Ver ejemplo simulado (offline)
              </button>
            )}
            <button
              type="button"
              className="btn btn-secundario"
              onClick={handleVolverDesdeError}
            >
              Volver atrás
            </button>
          </div>
        </section>
      )}

      {paso === "resultados" && (
        <Resultados
          key={resultadoSeq}
          datos={resultado}
          onReiniciar={handleReiniciar}
          onReintentar={ultimaPeticion ? handleReintentarUltima : null}
          onContinuarAclaracion={handleContinuarAclaracion}
        />
      )}

      {paso === "apoyo" && (
        <Apoyo
          mensaje={mensajeApoyo}
          onVolver={() => setPaso(pasoAnteriorAntesApoyo || "bienvenida")}
        />
      )}
    </main>
  );
}

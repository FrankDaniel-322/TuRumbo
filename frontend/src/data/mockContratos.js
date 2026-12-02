const caminos = [
  {
    carrera_id: "DEMO-2",
    ranking: 1,
    nombre: "Ruta ficticia 2",
    tipo: "Programa técnico",
    area: "Área de ensayo",
    duracion_anios: 2,
    pension_mensual_min_soles_ref: 25,
    pension_mensual_max_soles_ref: 175,
    requisitos: "Condición ficticia de ensayo",
    salidas_laborales: "Actividad ficticia",
    opcion_para_explorar: false,
    por_que_tu:
      "Tu interés por crear prototipos es una pista para explorar esta alternativa con tu tutor.",
    siguiente_paso:
      "Revisa el plan de estudios y conversa con tu tutor sobre lo que te interesa.",
  },
  {
    carrera_id: "DEMO-3",
    ranking: 2,
    nombre: "Ruta ficticia 3",
    tipo: "Programa técnico",
    area: "Área de ensayo",
    duracion_anios: 2,
    pension_mensual_min_soles_ref: 25,
    pension_mensual_max_soles_ref: 175,
    requisitos: "Condición ficticia de ensayo",
    salidas_laborales: "Actividad ficticia",
    opcion_para_explorar: false,
    por_que_tu:
      "Tu interés por crear prototipos es una pista para explorar esta alternativa con tu tutor.",
    siguiente_paso:
      "Revisa el plan de estudios y conversa con tu tutor sobre lo que te interesa.",
  },
  {
    carrera_id: "DEMO-1",
    ranking: 3,
    nombre: "Ruta ficticia 1",
    tipo: "Programa técnico",
    area: "Área de ensayo",
    duracion_anios: 2,
    pension_mensual_min_soles_ref: 25,
    pension_mensual_max_soles_ref: 175,
    requisitos: "Condición ficticia de ensayo",
    salidas_laborales: "Actividad ficticia",
    opcion_para_explorar: false,
    por_que_tu:
      "Tu interés por crear prototipos es una pista para explorar esta alternativa con tu tutor.",
    siguiente_paso:
      "Revisa el plan de estudios y conversa con tu tutor sobre lo que te interesa.",
  },
];

export const MOCK_ORIENTACION_CONTRATO = {
  estado: "orientacion",
  caminos,
  respuesta_preocupacion:
    "Revisa los costos referenciales de cada alternativa y consulta las condiciones de las instituciones antes de decidir.",
  familia:
    "Estas alternativas sirven para conversar y explorar juntos. La herramienta orienta y no decide por el estudiante.",
  verificado: true,
};

export const MOCK_ACLARACION_INICIAL = {
  necesita_aclaracion: true,
  pregunta_id: "demo-1",
  pregunta_aclaracion:
    "¿Qué tipo de alternativa de las mostradas te gustaría explorar primero?",
  opciones_aclaracion: [
    { id: "o1", etiqueta: "Programa técnico" },
    { id: "o2", etiqueta: "Carrera universitaria" },
  ],
  motivo_aclaracion: "empate",
  preguntas_realizadas: 1,
  max_preguntas: 3,
  finalizada: false,
  motivo_fin: null,
};

export const MOCK_BANCO_DEMO = {
  version: "demostracion_independiente_v1",
  demostracion: true,
  preguntas: [
    {
      id: "e1",
      texto: "En tu tiempo libre, ¿qué actividad de ensayo te gustaría explorar?",
      redacciones: [
        {
          id: "cercana",
          texto: "Pensando en un momento libre, ¿cuál de estas actividades probarías?",
        },
      ],
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo", etiquetas: ["crear prototipos"] },
        { id: "explorar", texto: "Explorar materiales de ensayo", etiquetas: ["explorar materiales"] },
        { id: "no_se", texto: "Todavía no lo sé", etiquetas: [] },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e2",
      texto: "En un proyecto de grupo, ¿qué tarea de ensayo escogerías?",
      redacciones: [
        {
          id: "cercana",
          texto: "Si prepararan algo en equipo, ¿con qué tarea te gustaría empezar?",
        },
      ],
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo", etiquetas: ["crear prototipos"] },
        { id: "explorar", texto: "Explorar materiales de ensayo", etiquetas: ["explorar materiales"] },
        { id: "no_se", texto: "Todavía no lo sé", etiquetas: [] },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e3",
      texto: "Para aprender algo nuevo, ¿qué experiencia de ensayo probarías?",
      redacciones: [
        {
          id: "cercana",
          texto: "¿Qué forma de explorar algo nuevo te llama más la atención?",
        },
      ],
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo", etiquetas: ["crear prototipos"] },
        { id: "explorar", texto: "Explorar materiales de ensayo", etiquetas: ["explorar materiales"] },
        { id: "no_se", texto: "Todavía no lo sé", etiquetas: [] },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e4",
      texto: "Ante un reto práctico, ¿qué actividad de ensayo elegirías?",
      redacciones: [
        {
          id: "cercana",
          texto: "Si tuvieras un reto por resolver, ¿qué te animarías a probar?",
        },
      ],
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo", etiquetas: ["crear prototipos"] },
        { id: "explorar", texto: "Explorar materiales de ensayo", etiquetas: ["explorar materiales"] },
        { id: "no_se", texto: "Todavía no lo sé", etiquetas: [] },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e5",
      texto: "En un taller de demostración, ¿qué estación visitarías?",
      redacciones: [
        {
          id: "cercana",
          texto: "Imaginando un taller, ¿dónde te gustaría detenerte primero?",
        },
      ],
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo", etiquetas: ["crear prototipos"] },
        { id: "explorar", texto: "Explorar materiales de ensayo", etiquetas: ["explorar materiales"] },
        { id: "no_se", texto: "Todavía no lo sé", etiquetas: [] },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e6",
      texto: "Si pudieras practicar una actividad de ensayo, ¿cuál sería?",
      redacciones: [
        {
          id: "cercana",
          texto: "De estas actividades, ¿cuál querrías conocer haciendo?",
        },
      ],
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo", etiquetas: ["crear prototipos"] },
        { id: "explorar", texto: "Explorar materiales de ensayo", etiquetas: ["explorar materiales"] },
        { id: "no_se", texto: "Todavía no lo sé", etiquetas: [] },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e7",
      texto: "Para un proyecto personal de ensayo, ¿qué opción explorarías?",
      redacciones: [
        {
          id: "cercana",
          texto: "Si hicieras algo por tu cuenta, ¿con qué opción comenzarías?",
        },
      ],
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo", etiquetas: ["crear prototipos"] },
        { id: "explorar", texto: "Explorar materiales de ensayo", etiquetas: ["explorar materiales"] },
        { id: "no_se", texto: "Todavía no lo sé", etiquetas: [] },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e8",
      texto: "Antes de ver las alternativas, ¿qué actividad de ensayo quisieras seguir explorando?",
      redacciones: [
        {
          id: "cercana",
          texto: "Para cerrar esta exploración, ¿qué actividad te gustaría conocer mejor?",
        },
      ],
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo", etiquetas: ["crear prototipos"] },
        { id: "explorar", texto: "Explorar materiales de ensayo", etiquetas: ["explorar materiales"] },
        { id: "no_se", texto: "Todavía no lo sé", etiquetas: [] },
      ],
      permite_texto_libre: true,
    },
  ],
};

export const MENSAJE_APOYO_OFICIAL =
  "Gracias por contarlo. Habla con una persona adulta de confianza o con el personal de apoyo de tu colegio. Si estás en peligro ahora, busca ayuda presencial inmediata.";

export const MOCK_PERFILES_DEMO = {
  P01: MOCK_ORIENTACION_CONTRATO,
  P03: {
    ...MOCK_ORIENTACION_CONTRATO,
    caminos: caminos.map((camino) => ({
      ...camino,
      area: "Arte y diseño",
      opcion_para_explorar: true,
    })),
  },
  P08: {
    ...MOCK_ORIENTACION_CONTRATO,
    caminos: caminos.map((camino) => ({
      ...camino,
      area: "Sociales y comunicación",
    })),
  },
  P10: {
    ...MOCK_ORIENTACION_CONTRATO,
    caminos: caminos.map((camino) => ({
      ...camino,
      opcion_para_explorar: true,
    })),
  },
};

export function crearMockOrientacion({
  ofrecerAclaracion = false,
  exploratoria = false,
} = {}) {
  const caminosMock = exploratoria
    ? MOCK_ORIENTACION_CONTRATO.caminos.map((camino) => ({
        ...camino,
        opcion_para_explorar: true,
        por_que_tu:
          "Esta alternativa requiere más exploración; faltan evidencias de afinidad.",
      }))
    : MOCK_ORIENTACION_CONTRATO.caminos.map((camino) => ({ ...camino }));
  const resultado = {
    ...MOCK_ORIENTACION_CONTRATO,
    caminos: caminosMock,
  };
  if (!ofrecerAclaracion) return resultado;
  return {
    resultado,
    aclaracion: { ...MOCK_ACLARACION_INICIAL },
    continuacion_id: `demo-aclaracion-${Date.now()}-${Math.random()}`,
  };
}

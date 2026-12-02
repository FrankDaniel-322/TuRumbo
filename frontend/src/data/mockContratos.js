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
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo" },
        { id: "explorar", texto: "Explorar materiales de ensayo" },
        { id: "no_se", texto: "Todavía no lo sé" },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e2",
      texto: "En un proyecto de grupo, ¿qué tarea de ensayo escogerías?",
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo" },
        { id: "explorar", texto: "Explorar materiales de ensayo" },
        { id: "no_se", texto: "Todavía no lo sé" },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e3",
      texto: "Para aprender algo nuevo, ¿qué experiencia de ensayo probarías?",
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo" },
        { id: "explorar", texto: "Explorar materiales de ensayo" },
        { id: "no_se", texto: "Todavía no lo sé" },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e4",
      texto: "Ante un reto práctico, ¿qué actividad de ensayo elegirías?",
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo" },
        { id: "explorar", texto: "Explorar materiales de ensayo" },
        { id: "no_se", texto: "Todavía no lo sé" },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e5",
      texto: "En un taller de demostración, ¿qué estación visitarías?",
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo" },
        { id: "explorar", texto: "Explorar materiales de ensayo" },
        { id: "no_se", texto: "Todavía no lo sé" },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e6",
      texto: "Si pudieras practicar una actividad de ensayo, ¿cuál sería?",
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo" },
        { id: "explorar", texto: "Explorar materiales de ensayo" },
        { id: "no_se", texto: "Todavía no lo sé" },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e7",
      texto: "Para un proyecto personal de ensayo, ¿qué opción explorarías?",
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo" },
        { id: "explorar", texto: "Explorar materiales de ensayo" },
        { id: "no_se", texto: "Todavía no lo sé" },
      ],
      permite_texto_libre: true,
    },
    {
      id: "e8",
      texto: "Antes de ver las alternativas, ¿qué actividad de ensayo quisieras seguir explorando?",
      alternativas: [
        { id: "crear", texto: "Crear prototipos de ensayo" },
        { id: "explorar", texto: "Explorar materiales de ensayo" },
        { id: "no_se", texto: "Todavía no lo sé" },
      ],
      permite_texto_libre: true,
    },
  ],
};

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

export function crearMockOrientacion({ ofrecerAclaracion = false } = {}) {
  const resultado = {
    ...MOCK_ORIENTACION_CONTRATO,
    caminos: MOCK_ORIENTACION_CONTRATO.caminos.map((camino) => ({ ...camino })),
  };
  if (!ofrecerAclaracion) return resultado;
  return {
    resultado,
    aclaracion: { ...MOCK_ACLARACION_INICIAL },
    continuacion_id: `demo-aclaracion-${Date.now()}-${Math.random()}`,
  };
}

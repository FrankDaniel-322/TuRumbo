function formatearSueldo(sueldo) {
  if (!sueldo || typeof sueldo !== "object") {
    return "Dato salarial no disponible";
  }
  const { prom, min, max, nivel, fuente } = sueldo;
  const tieneRango = min != null || max != null || prom != null;
  if (!tieneRango) {
    return "Dato salarial no disponible";
  }

  const partesCifra = [];
  if (prom != null) partesCifra.push(`Prom. S/ ${prom}`);
  if (min != null && max != null) {
    partesCifra.push(`Rango S/ ${min} - S/ ${max}`);
  } else if (min != null) {
    partesCifra.push(`Desde S/ ${min}`);
  } else if (max != null) {
    partesCifra.push(`Hasta S/ ${max}`);
  }

  const etiquetaNivel = nivel ? ` (${nivel})` : "";
  const etiquetaFuente = fuente ? ` · Fuente: ${fuente}` : " · Fuente no especificada";

  return `${partesCifra.join(" · ")}${etiquetaNivel}${etiquetaFuente}`;
}

function formatearPension(camino) {
  const minVal = camino.pension_min;
  const maxVal = camino.pension_max;

  if (minVal == null && maxVal == null) {
    return "Dato no disponible";
  }
  if (minVal === 0 && maxVal === 0) {
    return camino.opcion_publica ? "S/ 0 (pública / gratuita)" : "S/ 0 referencial";
  }
  if (minVal != null && maxVal != null) {
    return `S/ ${minVal} - S/ ${maxVal} / mes (referencial)`;
  }
  return `S/ ${minVal ?? maxVal} / mes (referencial)`;
}

function formatearCostoTotal(camino) {
  const minVal = camino.costo_total_min;
  const maxVal = camino.costo_total_max;
  if (minVal == null && maxVal == null) {
    return "Dato no disponible";
  }
  if (minVal != null && maxVal != null) {
    return `S/ ${minVal} - S/ ${maxVal} (estimado)`;
  }
  return `S/ ${minVal ?? maxVal} (estimado)`;
}

export default function TarjetaCamino({ camino }) {
  if (!camino) {
    return (
      <article className="tarjeta-camino">
        <p>No hay información disponible para este camino.</p>
      </article>
    );
  }

  const salidasTexto = Array.isArray(camino.salidas)
    ? camino.salidas.join("; ")
    : camino.salidas || "Dato no disponible";

  const duracionTexto =
    camino.duracion_anios != null
      ? `${camino.duracion_anios} ${camino.duracion_anios === 1 ? "año" : "años"}`
      : "Dato no disponible";

  const noDisponibles = Array.isArray(camino.datos_no_disponibles)
    ? camino.datos_no_disponibles
    : [];

  return (
    <article className="tarjeta-camino">
      <div className="tarjeta-cabecera">
        <div>
          {camino.tipo && <span className="tipo-badge">{camino.tipo}</span>}
          {camino.opcion_para_explorar && (
            <span className="explorar-badge">Opción para explorar</span>
          )}
          <h2>{camino.carrera || "Camino sin nombre"}</h2>
          <p className="camino-area">Área: {camino.area || "Dato no disponible"}</p>
        </div>
        {camino.ranking != null && (
          <span className="ranking-badge">#{camino.ranking}</span>
        )}
      </div>

      <div className="bloque-info">
        <h3>¿Por qué encaja contigo?</h3>
        <p>{camino.por_que_tu || "Explicación no disponible."}</p>
      </div>

      <dl className="datos-grid">
        <div>
          <dt>Duración</dt>
          <dd>{duracionTexto}</dd>
        </div>
        <div>
          <dt>Pensión mensual referencial</dt>
          <dd>{formatearPension(camino)}</dd>
        </div>
        <div>
          <dt>Costo total estimado</dt>
          <dd>{formatearCostoTotal(camino)}</dd>
        </div>
        <div>
          <dt>Salidas laborales</dt>
          <dd>{salidasTexto}</dd>
        </div>
        <div>
          <dt>Referencia salarial</dt>
          <dd>{formatearSueldo(camino.sueldo)}</dd>
        </div>
        <div>
          <dt>Asequibilidad</dt>
          <dd>{camino.asequibilidad || "Dato no disponible"}</dd>
        </div>
      </dl>

      {Array.isArray(camino.alertas) && camino.alertas.length > 0 && (
        <div className="alertas-lista">
          <strong>Puntos a tener en cuenta:</strong>
          <ul>
            {camino.alertas.map((alerta, idx) => (
              <li key={idx}>{alerta}</li>
            ))}
          </ul>
        </div>
      )}

      {noDisponibles.length > 0 && (
        <div className="aviso-verificacion">
          <strong>Datos no disponibles:</strong> {noDisponibles.join(" · ")}
        </div>
      )}
    </article>
  );
}
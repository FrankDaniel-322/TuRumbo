import BotonWhatsApp from "../components/BotonWhatsApp";

export default function VistaFamilia({
  familia,
  noVerificado = false,
  esSimulacion = false,
}) {
  if (noVerificado) {
    return (
      <section className="vista-familia">
        <h2>Para conversar en casa</h2>
        <div className="aviso-verificacion" role="status">
          El resumen familiar no superó la verificación automática, por eso no se
          muestra ni se habilita su envío por WhatsApp. Pueden revisar juntos los
          datos oficiales de cada camino en la pestaña anterior o reintentar la
          orientación.
        </div>
      </section>
    );
  }

  if (!familia) {
    return (
      <div className="vista-familia">
        <p>El resumen familiar aún no está disponible.</p>
      </div>
    );
  }

  const familiaParaCompartir = esSimulacion
    ? {
        ...familia,
        titulo: `[Ejemplo simulado] ${familia.titulo || "Para conversar en casa"}`,
      }
    : familia;

  return (
    <section className="vista-familia">
      {esSimulacion && (
        <p className="aviso-simulacion" role="status">
          Este resumen corresponde a una <strong>simulación de ejemplo</strong>, no a
          una evaluación conectada al servidor.
        </p>
      )}

      <h2>{familia.titulo || "Para conversar en casa"}</h2>

      {familia.por_que && (
        <p className="familia-parrafada">{familia.por_que}</p>
      )}

      {Array.isArray(familia.caminos) && familia.caminos.length > 0 && (
        <ul className="familia-caminos">
          {familia.caminos.map((texto, idx) => (
            <li key={idx}>
              <strong>Camino {idx + 1}:</strong> {texto}
            </li>
          ))}
        </ul>
      )}

      <p className="familia-cierre">
        {familia.cierre ||
          "Esta herramienta orienta, no decide. Lo mejor es conversarlo juntos y, si pueden, con el tutor o psicólogo del colegio."}
      </p>

      <div className="familia-acciones">
        <BotonWhatsApp familia={familiaParaCompartir} />
      </div>
    </section>
  );
}

import BotonWhatsApp from "../components/BotonWhatsApp";

export default function VistaFamilia({ familia }) {
  if (!familia) {
    return (
      <div className="vista-familia">
        <p>El resumen familiar aún no está disponible.</p>
      </div>
    );
  }

  return (
    <section className="vista-familia">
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
        <BotonWhatsApp familia={familia} />
      </div>
    </section>
  );
}
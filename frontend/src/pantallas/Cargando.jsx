export default function Cargando({ mensaje = "Preparando tus opciones orientativas..." }) {
  return (
    <section className="pantalla cargando" role="status" aria-live="polite">
      <div className="spinner" aria-hidden="true" />
      <h2>Cargando</h2>
      <p className="subtitulo">{mensaje}</p>
    </section>
  );
}
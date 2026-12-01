import Mascota from "../components/Mascota";

const PERFILES_DEMO = [
  { id: "P01", etiqueta: "P01", titulo: "Perfil tecnológico / lógico" },
  { id: "P03", etiqueta: "P03", titulo: "Perfil creativo / diseño" },
  { id: "P08", etiqueta: "P08", titulo: "Perfil social / comunitario" },
  { id: "P10", etiqueta: "P10", titulo: "Perfil gestión / negocios" },
];

export default function Bienvenida({ onIniciar, onDemo, cargandoDemo }) {
  return (
    <section className="pantalla bienvenida">
      <div className="bienvenida-hero">
        <div>
          <span className="etiqueta-pill">Orientación vocacional en español</span>
          <h1>
            Explora caminos formativos con <span className="texto-acento">TuRumbo</span>
          </h1>
          <p className="subtitulo">
            Responde escenarios cotidianos, fortalezas, cursos y presupuesto referencial
            para revisar opciones formativas y conversar en familia.
          </p>
          <p className="aviso-privacidad">
            No pedimos ni guardamos datos personales reales de menores.
          </p>
          <div className="acciones-principales">
            <button
              type="button"
              className="btn btn-primario btn-xl"
              onClick={onIniciar}
              disabled={cargandoDemo}
            >
              Comenzar entrevista
            </button>
          </div>
        </div>

        <aside className="bienvenida-rumbo">
          <Mascota conteo={{}} size={200} />
          <p className="rumbo-burbuja">
            Acompaño tu recorrido paso a paso; esta herramienta orienta, no decide.
          </p>
        </aside>
      </div>

      <div className="bloque-demo">
        <p className="demo-titulo">Probar vista rápida con perfiles demo:</p>
        <div className="demo-grid">
          {PERFILES_DEMO.map((perfil) => (
            <button
              key={perfil.id}
              type="button"
              className="btn btn-demo"
              onClick={() => onDemo(perfil.id)}
              disabled={cargandoDemo}
            >
              <span className="demo-tag">{perfil.etiqueta}</span>
              <strong>{perfil.titulo}</strong>
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}